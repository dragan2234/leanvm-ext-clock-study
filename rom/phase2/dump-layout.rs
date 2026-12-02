#[cfg(test)]
#[test]
fn issue414_cost_metadata() {
    use crate::Program;
    use crate::commitment::{LOG_BATCH, MIN_MU};
    use crate::cpu::filler::{FillBlocks, SIZES};
    use crate::rv::{Ext, Hash, RegisterFile};
    use crate::tables::Clock;
    use flock::circuit::Builder;
    use std::collections::BTreeSet;

    let fill_variant: usize = SIZES
        .iter()
        .copied()
        .filter(|&size| size > 0)
        .map(|size| size + 1)
        .sum();
    println!(
        "meta,{LOG_BATCH},{MIN_MU},{},{},{fill_variant}",
        FillBlocks::WORDS,
        RegisterFile::CELLS
    );
    for (t, table) in ClassTable::all().iter() {
        let ports: BTreeSet<_> = table
            .word_columns(crate::tables::Part::Class)
            .chain(table.word_columns(crate::tables::Part::Clock))
            .map(|(_, column)| column)
            .collect();
        let regs = table.register_bits();
        let plain = table.n_committed_columns() - ports.len() - regs.fields.len();
        let class_stride = CircuitId::class(t).map_or(0, |c| 1 << c.stride_log());
        let clock = CircuitId::clock(t);
        println!(
            "table,{},{plain},{},{class_stride},{},{},{}",
            t.name(),
            regs.n_slices(),
            1 << clock.stride_log(),
            t.spec().min_rows(),
            clock.circuit().useful_bits()
        );
    }
    let root = std::path::Path::new(env!("CARGO_MANIFEST_DIR")).join("../../programs");
    for (name, guest) in [
        ("xmss400", "leanxmss"),
        ("sphincs104", "leansphincs"),
        ("da1", "leanda"),
        ("hash50000", "hash"),
    ] {
        let elf = std::fs::read(root.join(guest).join(format!("{guest}.elf"))).unwrap();
        let g = crate::rv::Guest::from_elf(&elf).unwrap();
        let p = Program::from_elf(&elf).unwrap();
        let sizes = Sizes::of(p.rv());
        println!(
            "program,{name},{},{},{},{}",
            1 << sizes.log_bytecode,
            1 << sizes.log_ram,
            1 << sizes.log_advice,
            g.text.len()
        );
    }

    // Hypothetical clock shapes only. No interpreter, protocol or table changes.
    let slots = Clock::REG_SLOTS;
    let scalar = Clock::circuit(&[slots[0], slots[2]]);
    let ext_slots = TableId::EXT
        .spec()
        .slots()
        .into_iter()
        .filter(|&slot| !(0..4).any(|k| slot == Clock::limb_slot(k)))
        .collect::<Vec<_>>();
    let ext = Ext::clock_circuit(&ext_slots);
    let ext_skip_x0 = ext_slots
        .iter()
        .copied()
        .filter(|&slot| slot != Clock::limb_slot(4) && slot != Clock::limb_slot(5))
        .collect::<Vec<_>>();
    let ext_skip_x0 = Ext::clock_circuit(&ext_skip_x0);
    let hash_slots = TableId::HASH
        .spec()
        .slots()
        .into_iter()
        .filter(|&slot| !(0..4).any(|k| slot == Clock::block_slot(k)))
        .collect::<Vec<_>>();
    assert_eq!(Hash::WORDS, 16);
    let hash = Clock::circuit(&hash_slots);
    let hash_single = Clock::circuit(
        &TableId::HASH
            .spec()
            .slots()
            .into_iter()
            .filter(|&slot| slot != Clock::block_slot(0))
            .collect::<Vec<_>>(),
    );
    for (name, c) in [
        ("scalar", scalar),
        ("ext", ext),
        ("ext_skip_x0", ext_skip_x0),
        ("hash", hash),
        ("hash_single", hash_single),
    ] {
        println!("short_clock,{name},{},{}", c.k_log(), c.useful_bits());
    }

    // Price a separate Flock adapter. Borrowed input words match existing row
    // operands. It exposes the clock's live bit and masks all address/value
    // bits on padding rows. and_output stores each product in its output port.
    for n in [1, 4] {
        let mut inputs = vec![64; 1 + 2 * n];
        inputs[0] = Clock::CLOCK_BITS;
        let mut outputs = vec![64; 1 + 2 * n];
        outputs[0] = 1;
        let mut c = Builder::new(&inputs, &outputs);
        let live = c.input::<{ Clock::CLOCK_BITS }>(0)[Clock::LIVE_BIT as usize];
        c.output(0, 0, live);
        for i in 1..inputs.len() {
            for (bit, wire) in c.input::<64>(i).into_iter().enumerate() {
                c.and_output(i, bit, live, wire);
            }
        }
        let c = c.finish();
        println!(
            "adapter,{n},{},{},{}",
            c.k_log(),
            c.useful_bits(),
            (1 << c.k_log()) / 64
        );
    }
}
