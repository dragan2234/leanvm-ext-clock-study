#!/usr/bin/env python3
"""Derive EXT positions, full DA costs, and break-even budgets from the saved inputs."""
import argparse
import csv
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent


def predecessor_products(slot):
    # The low 5 current bits come from the slot, while bits 5..39 are live wires.
    if slot == 0:
        return 40 - 5
    first_one = (slot & -slot).bit_length() - 1
    return 39 - first_one


def components(slots):
    per_slot = {slot: predecessor_products(slot) for slot in slots}
    n = len(slots)
    return {
        "reserved_input_and_output_ports": 64 * (1 + n + 4 + 1 + 2 + 6),
        "constant": 1,
        "order_carries": sum(per_slot.values()),
        "order_and_live_aggregation": 2 * (n - 1) + 2,
        "additional_step_tail_positions": 0,
        "three_pairs_of_address_increment_carries": 3 * ((62 - 3) + (62 - 4)),
    }


def lane_round(words, log_batch, min_mu):
    width = 1 << (max(min_mu, (words - 1).bit_length()) - log_batch)
    return ((words + width - 1) // width) * width


def read_shapes(path):
    shapes = {}
    for line in path.read_text().splitlines():
        if line.startswith("shape,"):
            _, name, positions, log, stride = line.split(",")
            shapes[name] = (int(positions), int(log), int(stride))
    return shapes


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--shapes", type=Path, default=ROOT / "shapes.txt")
    args = parser.parse_args()
    shapes = read_shapes(args.shapes)
    original = [0, 1, 3, *range(4, 13)]
    rom_slots = [slot for slot in original if slot not in range(4, 8)]
    for name, slots in [("current", original), ("phase2_short", rom_slots)]:
        result = components(slots)
        assert sum(result.values()) == shapes[name][0]
        print("clock", name, result, sep=",", file=sys.stderr)
    assert shapes["carry_masks"][0] == 2078 - 2 * (59 + 58)
    assert shapes["carry_masks_live_port"][0] == shapes["carry_masks"][0] + 64
    assert shapes["packed_flags"][0] == 2078 - 64
    assert shapes["fixed_base_accumulate"][0] == 2078 - 5 * 64 - (59 + 58)
    assert shapes["fixed_carry_masks_no_rom"][0] == 2495 - 5 * 64 - 3 * (59 + 58)
    assert shapes["fused_rom_ld"][0] == 335 + 6 * 64 + 63
    metadata = (ROOT / "phase2" / "layout.txt").read_text().splitlines()
    _, log_batch, min_mu, *_ = metadata[0].split(",")
    log_batch, min_mu = int(log_batch), int(min_mu)

    rows = {}
    with (ROOT / "phase2" / "costs.csv").open(newline="") as source:
        for row in csv.DictReader(source):
            if row["workload"] == "da1" and row["scenario"] == "precompile":
                rows[row["layout"]] = row
    phase2_open = rows["optimistic_overflow_skip_x0"]
    phase2_guard = rows["guarded_overflow_skip_x0"]
    phase2_single = rows["zero_adapter_price"]
    stock = int(phase2_open["before"])
    stock_lane = int(phase2_open["before_lane_words"])
    ext_rows = int(dict(x.split(":") for x in phase2_open["table_heights"].split(";"))["EXT"])
    ext_delta = ext_rows * (shapes["phase2_short"][2] - shapes["carry_masks_live_port"][2])
    assert ext_rows == 32768 and ext_delta == 1048576

    # This price includes Phase 2's producer/shared columns, all table heights,
    # filler bytecode, and register packing. It has a 32-word EXT clock and no guards.
    floor = int(phase2_open["after"])
    assert int(phase2_open["ext_words_excluding_register_packing"]) == ext_rows * (14 + 32)
    ld_rows = int(phase2_open["rom_ld_height"]) + int(phase2_open["ld_overflow_height"])
    assert ld_rows == 131104
    scalar_guard = ld_rows * 8
    ext_guard = ext_rows * 32
    assert floor + scalar_guard + ext_guard == int(phase2_guard["after"])
    # Relative to the split no-adapter LD: +8 clock, -4 independent adder,
    # -1 independent cell (the same value becomes a fused input port).
    fused_ld_words = (3 + shapes["fused_rom_ld"][2])
    scalar_fused = ld_rows * (fused_ld_words - (4 + 4 + 8))
    assert scalar_fused == 393312
    assert stock_lane == lane_round(stock, log_batch, min_mu)
    lane_step = 1 << ((stock - 1).bit_length() - log_batch)
    better_lane_target = stock_lane - lane_step

    milestones = [
        ("current_pinned", stock),
        ("narrow_clock_no_rom", stock - ext_delta),
        ("phase2_guarded_single_rom_ld", int(rows["guarded"]["after"])),
        ("phase2_guarded_overflow_no_x0", int(phase2_guard["after"])),
        ("narrow_clock_single_rom_ld_zero_routing_price", int(phase2_single["after"]) - ext_delta),
        ("overflow_narrow_clock_routing_at_zero", floor),
        ("overflow_ext_quadratic_scalar_separate", floor + scalar_guard),
        ("overflow_ext_quadratic_scalar_fused", floor + scalar_fused),
        ("overflow_ext_quadratic_scalar_fused_materialized_producer",
         floor + scalar_fused + int(rows["materialized_private_advice"]["extra_advice_frobenius_words"])),
    ]
    writer = csv.writer(sys.stdout, lineterminator="\n")
    writer.writerow(["design", "placed", "delta_vs_pinned", "saved_pct_vs_pinned", "pcs_lane_words", "lane_delta_vs_pinned"])
    for name, placed in milestones:
        lane = lane_round(placed, log_batch, min_mu)
        writer.writerow([name, placed, placed - stock, f"{100 * (stock - placed) / stock:.6f}", lane, lane - stock_lane])
    print(f"break_even,placed_budget,{stock - floor},remaining_after_fused_ld,{stock - floor - scalar_fused}", file=sys.stderr)
    print(f"break_even,one_lane_less_budget,{better_lane_target - floor},remaining_after_fused_ld,{better_lane_target - floor - scalar_fused}", file=sys.stderr)
    print(f"break_even,vs_narrow_no_rom,{stock - ext_delta - floor},remaining_after_fused_ld,{stock - ext_delta - floor - scalar_fused}", file=sys.stderr)
    print(f"break_even,five_pct_budget,{stock * 95 // 100 - floor},target,{stock * 95 // 100}", file=sys.stderr)


if __name__ == "__main__":
    main()
