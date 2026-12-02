#!/usr/bin/env python3
"""Price the pinned plain witness and explicit, hypothetical ROM layouts."""
import argparse
import csv
from collections import defaultdict
from dataclasses import dataclass, replace
from pathlib import Path
import re
import sys

HERE = Path(__file__).resolve().parent


@dataclass(frozen=True)
class Shape:
    plain: int
    register_bits: int
    arithmetic: int
    clock: int
    floor: int
    adapter: int = 0

    @property
    def words(self):
        return self.plain + self.arithmetic + self.clock + self.adapter


def next_power(n):
    return 1 << (max(1, n) - 1).bit_length()


def metadata(path):
    result = defaultdict(dict)
    for line in path.read_text().splitlines():
        series = line.split(",")
        if series[0] == "meta":
            result["meta"] = tuple(map(int, series[1:]))
        elif series[0] in {"table", "program", "short_clock", "adapter"}:
            kind, name, *values = series
            result[kind][name] = tuple(map(int, values))
    return result


def observations(path):
    lines = path.read_text().splitlines()
    base = {}
    heights = {}
    for line in lines:
        if line.startswith("table,"):
            _, table, live, padded = line.split(",")
            base[table], heights[table] = int(live), int(padded)
    header = next(i for i, line in enumerate(lines) if line.startswith("source,"))
    counts = {
        (row.pop("source"), row.pop("region")): {k: int(v) for k, v in row.items()}
        for row in csv.DictReader(lines[header:])
    }
    reported = int(re.search(r"committed_words=(\d+)", lines[0])[1])
    return reported, base, heights, counts


def padded(live, shapes):
    rows = {t: max(shapes[t].floor, next_power(n)) for t, n in live.items()}
    jumps = sum((rows[t] - n) // 128 + ((rows[t] - n) % 128).bit_count()
                for t, n in live.items() if t != "ALU")
    rows["ALU"] = max(shapes["ALU"].floor, next_power(live["ALU"] + jumps))
    return rows, jumps


def register_words(shapes, live_lengths, rows):
    # Same-height first fit, as in RegisterWord::of. In the jagged
    # sensitivity each packed word is charged through its longest member.
    groups = defaultdict(list)
    for table, shape in shapes.items():
        for i, (bits, length) in enumerate(groups[rows[table]]):
            if bits + shape.register_bits <= 64:
                groups[rows[table]][i] = (bits + shape.register_bits, max(length, live_lengths[table]))
                break
        else:
            groups[rows[table]].append((shape.register_bits, live_lengths[table]))
    return sum(length for group in groups.values() for _, length in group)


def account(live, shapes, shared, lane_log, min_mu, jagged=False):
    heights, jumps = padded(live, shapes)
    lengths = {t: n + 1 for t, n in live.items()} if jagged else heights
    columns = sum(lengths[t] * s.words for t, s in shapes.items())
    registers = register_words(shapes, lengths, heights)
    placed = shared + columns + registers
    mu = max(min_mu, (placed - 1).bit_length())
    lane = 1 << (mu - lane_log)
    return placed, ((placed + lane - 1) // lane) * lane, heights, registers, jumps


def short_shape(shape, stride, adapter):
    strides = [s for s in (shape.arithmetic, stride, adapter) if s]
    floor = max(8, 8192 // (64 * min(strides)))
    return replace(shape, clock=stride, adapter=adapter, floor=floor)


def scenario(design, base, shapes, counts, cap, data, guard, split, hash_variants, skip_x0):
    live = base.copy()
    variant = shapes.copy()
    read_key = "reads_on_cells_never_written"
    assert all(counts[s, "advice"]["writes"] == 0 for s in ["all", "hash", "ext"])
    assert counts["hash", "advice"]["reads"] == 0
    shadow = design == "scalar" and bool(counts["ext", "advice"]["reads"])
    adv = sum(counts[t, "advice"][read_key] for t in ("load1", "load2", "load4", "load8"))
    high = counts["ext", "advice"][read_key] if design != "scalar" else 0
    scalar_adapter, wide_adapter = (data["adapter"][str(w)][2] if guard else 0 for w in (1, 4))
    scalar_clock, ext_clock, hash_clock = (1 << (data["short_clock"][t][0] - 6)
                                          for t in ("scalar", "ext_skip_x0" if skip_x0 else "ext", "hash"))
    for t, kinds in {"LOAD": ("load1", "load2", "load4"), "LD": ("load8",)}.items():
        n = sum(counts[k, "advice"][read_key] for k in kinds)
        if design == "constants":
            n += sum(counts[k, "file_backed_ram"][read_key] for k in kinds)
        if n:
            live[t] -= n
            rom = short_shape(shapes[t], scalar_clock, scalar_adapter)
            # Optional second copy that avoids a barely crossed padding cliff.
            large = 1 << (n.bit_length() - 1)
            if split and t == "LD" and n > rom.floor and 0 < n - large <= large // 8:
                live["LD_ROM_OVERFLOW"] = n - large
                variant["LD_ROM_OVERFLOW"] = rom
                n = large
            live[f"{t}_ROM"] = n
            variant[f"{t}_ROM"] = rom

    if high:
        assert high == 4 * live["EXT"]
        assert counts["ext", "total"]["pulls"] == 7 * live["EXT"]
        # Specialize the sole live EXT mode for this program, retaining the
        # ordered accumulator inputs/outputs. The optimistic sensitivity
        # binds the base-form flags and implicit zero lanes algebraically.
        variant["EXT"] = short_shape(shapes["EXT"], ext_clock, wide_adapter)

    constant_words = 0
    if design == "constants":
        n = counts["all", "file_backed_ram"]["unique_read_never_written"]
        constant_words = next_power(n) if n else 0
        events = counts["hash", "file_backed_ram"][read_key]
        assert events == 4 and counts["ext", "file_backed_ram"][read_key] == 0
        # One fixed four-slot mask is the primary inference. The second
        # sensitivity prices four singleton masks as four separate variants.
        live["HASH"] -= hash_variants
        if hash_variants == 4:
            # All 16 memory slots originally timestamped. One-slot removal
            # leaves the same packed width, with a one-lookup adapter.
            for i in range(4):
                live[f"HASH_ROM_{i}"] = 1
                single_clock = 1 << (data["short_clock"]["hash_single"][0] - 6)
                variant[f"HASH_ROM_{i}"] = short_shape(shapes["HASH"], single_clock, scalar_adapter)
        else:
            live["HASH_ROM"] = 1
            variant["HASH_ROM"] = short_shape(shapes["HASH"], hash_clock, wide_adapter)

    # Advice values always use the existing committed seed, including in the
    # shadow case. The new count is a packed u64 per advice address. The
    # singleton multiplicity pays for a neutral, disjoint padding tuple.
    advice_and_mult = cap * (4 if shadow else 2)
    return live, variant, advice_and_mult + constant_words + 1, adv, high, constant_words


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--layout", type=Path, default=HERE / "layout.txt")
    p.add_argument("--results", type=Path, default=HERE / "inputs")
    p.add_argument("--csv", type=Path)
    p.add_argument("--baseline-csv", type=Path)
    args = p.parse_args()
    data = metadata(args.layout)
    lane_log, min_mu, fill_words, register_capacity, variant_fill = data["meta"]
    shapes = {name: Shape(*shape[:5]) for name, shape in data["table"].items()}
    records = []
    breakdown = []
    for name, (bytecode, ram, advice, text) in data["program"].items():
        reported, base, heights, counts = observations(args.results / f"{name}.csv")
        static = 2 * register_capacity + 2 * ram
        assert bytecode == next_power(text + fill_words + 3)
        baseline = {}
        for jagged in (False, True):
            base_cost = account(base, shapes, static + bytecode + 3 * advice, lane_log, min_mu, jagged)
            baseline[jagged] = base_cost
            if not jagged:
                assert base_cost[0] == reported, (name, base_cost[0], reported)
                assert base_cost[2] == heights, (name, base_cost[2], heights)
                components = {
                    "register_final_and_timestamp": 2 * register_capacity,
                    "ram_final_and_timestamp": 2 * ram,
                    "advice_initial": advice,
                    "advice_final": advice,
                    "advice_timestamp": advice,
                    "bytecode_multiplicity": bytecode,
                    "register_numbers_packed": base_cost[3],
                }
                for table, shape in shapes.items():
                    for part in ("plain", "arithmetic", "clock"):
                        components[f"{table}.{part}"] = heights[table] * getattr(shape, part)
                assert sum(components.values()) == reported
                breakdown.extend({"workload": name, "component": kind, "words": words}
                                 for kind, words in components.items())
        for layout, guard, split, hash_variants, jagged, skip_x0 in (
            ("guarded", True, False, 1, False, False),
            ("guarded_overflow", True, True, 1, False, False),
            ("guarded_four_hash_masks", True, False, 4, False, False),
            ("zero_adapter_price", False, False, 1, False, False),
            ("jagged_guarded", True, False, 1, True, False),
            ("jagged_zero_adapter_price", False, False, 1, True, False),
            ("optimistic_overflow_skip_x0", False, True, 1, False, True),
            ("guarded_overflow_skip_x0", True, True, 1, False, True),
            ("materialized_private_advice", True, False, 1, False, False),
        ):
            for design in ("scalar", "precompile", "constants"):
                if hash_variants != 1 and design != "constants":
                    continue
                live, variant, shared_rom, adv_reads, ext_reads, constant_words = scenario(
                    design, base, shapes, counts, advice, data, guard, split, hash_variants, skip_x0)
                code = next_power(text + fill_words + 3 + variant_fill * (len(variant) - len(shapes)))
                cost = account(live, variant, static + code + shared_rom, lane_log, min_mu, jagged)
                ext_total = live["EXT"] * variant["EXT"].words
                before, before_lanes, _, regs_before, _ = baseline[jagged]
                after, after_lanes, padded_rows, regs_after, jumps = cost
                pulls_bound = sum(padded_rows[t] for t in ("LOAD_ROM", "LD_ROM", "LD_ROM_OVERFLOW") if t in padded_rows)
                pulls_bound += 4 * padded_rows["EXT"] if ext_reads else 0
                if design == "constants":
                    pulls_bound += sum(padded_rows[t] for t in padded_rows if t.startswith("HASH_ROM_"))
                    pulls_bound += 4 * padded_rows.get("HASH_ROM", 0)
                bits = pulls_bound.bit_length()
                assert bits <= 64
                extra_advice = advice * (bits - 1) if layout == "materialized_private_advice" else 0
                if extra_advice:
                    cost = account(live, variant, static + code + shared_rom + extra_advice, lane_log, min_mu, jagged)
                    after, after_lanes = cost[:2]
                exposure = (adv_reads + ext_reads +
                            (counts["all", "file_backed_ram"]["reads_on_cells_never_written"] if constant_words else 0))
                records.append({
                    "workload": name, "layout": layout, "scenario": design,
                    "before": before, "after": after, "saved": before - after,
                    "saved_pct": f"{100 * (before - after) / before:.6f}",
                    "before_lane_words": before_lanes, "after_lane_words": after_lanes,
                    "candidate_live_predecessor_ports": exposure,
                    "producer_counter_bits": bits,
                    "added_producer_leaves": bits * (advice + constant_words + 1),
                    "added_producer_factor_cap": ((1 << bits) - 1) * (advice + constant_words + 1),
                    "old_advice_words": 3 * advice, "new_advice_words": shared_rom - constant_words - 1,
                    "extra_advice_frobenius_words": extra_advice,
                    "constant_multiplicity_words": constant_words, "dummy_multiplicity_words": 1,
                    "old_bytecode_words": bytecode, "new_bytecode_words": code,
                    "old_register_packing": regs_before, "new_register_packing": regs_after,
                    "new_fill_jumps": jumps,
                    "scalar_advice_reads": adv_reads, "ext_advice_reads_moved": ext_reads,
                    "mut_ld_live": live["LD"], "mut_ld_height": padded_rows["LD"],
                    "rom_ld_height": padded_rows.get("LD_ROM", 0),
                    "ld_overflow_height": padded_rows.get("LD_ROM_OVERFLOW", 0),
                    "ext_words_excluding_register_packing": ext_total,
                    "table_heights": ";".join(f"{t}:{height}" for t, height in padded_rows.items()),
                })
    dest = args.csv.open("w", newline="") if args.csv else sys.stdout
    writer = csv.DictWriter(dest, fieldnames=records[0])
    writer.writeheader()
    writer.writerows(records)
    if args.csv:
        dest.close()
    if args.baseline_csv:
        with args.baseline_csv.open("w", newline="") as output:
            writer = csv.DictWriter(output, fieldnames=breakdown[0])
            writer.writeheader()
            writer.writerows(breakdown)


if __name__ == "__main__":
    main()
