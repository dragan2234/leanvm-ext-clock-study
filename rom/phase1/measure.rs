use leanvm::{Class, Clock, Ext, Hash, Limb, Machine, MemoryAccess, Program, Region};
use leanvm_guest::{PublicValues, Run};
use std::collections::HashMap;
use std::ops::Range;

const REGIONS: [&str; 4] = ["advice", "file_backed_ram", "other_ram", "total"];
const SOURCES: [&str; 11] = [
    "load1", "load2", "load4", "load8", "store1", "store2", "store4", "store8", "hash", "ext",
    "all",
];

#[derive(Clone, Copy, Default)]
struct Counts {
    pulls: u64,
    reads: u64,
    writes: u64,
}

type Cells = HashMap<u64, Counts>;

fn record(cells: &mut Cells, address: u64, read: bool, write: bool) {
    assert_eq!(address & 7, 0);
    let count = cells.entry(address).or_default();
    count.pulls += 1;
    count.reads += u64::from(read);
    count.writes += u64::from(write);
}

// The link script merges .rodata, .data and GOT. Use file-backed non-text
// PT_LOAD bytes as a proxy for the initial image, never as a ROM declaration.
fn file_data(elf: &[u8]) -> Vec<Range<u64>> {
    let word = |off| u64::from_le_bytes(elf[off..off + 8].try_into().unwrap());
    let half = |off| u16::from_le_bytes(elf[off..off + 2].try_into().unwrap()) as usize;
    let base = word(32) as usize;
    (0..half(56))
        .filter_map(|index| {
            let ph = base + index * half(54);
            let kind = word(ph) as u32;
            let flags = word(ph) >> 32;
            let start = word(ph + 16);
            let bytes = word(ph + 32);
            (kind == 1 && flags & 1 == 0 && bytes != 0).then_some(start..start + bytes)
        })
        .collect()
}

fn main() {
    let workload = std::env::args().nth(1).expect("workload");
    let (elf, run) = match workload.as_str() {
        "xmss400" => (leanxmss_host::ELF, leanxmss_host::batch(400).run),
        "sphincs104" => (leansphincs_host::ELF, leansphincs_host::batch(104).run),
        "da1" => (leanda_host::ELF, leanda_host::blobs(1)),
        "hash50000" => {
            let length = 50_000u64;
            let data: Vec<_> = (0..length).map(|i| (i % 251) as u8).collect();
            let digest = primitives::hash::digest_words(&primitives::hash::hash(&data));
            let mut public = PublicValues::new();
            public.commit(&length).commit(&digest);
            (
                include_bytes!("../../../hash/hash.elf").as_slice(),
                Run {
                    advice: vec![length],
                    expected: public.digest(),
                },
            )
        }
        _ => panic!("unknown workload {workload}"),
    };

    let file_data = file_data(elf);
    let program = Program::from_elf(elf).unwrap();
    let p = program.rv();
    let mut vm = Machine::new(p, &run.advice);
    let mut accesses: [Cells; 10] = Default::default();
    let mut instructions = [0u64; 10];
    let mut steps = 0;
    while !vm.halted() {
        assert!(steps < 20_000_000, "step limit");
        let step = vm.step().unwrap();
        steps += 1;
        let entry = &p.entries()[step.index];
        match step.memory {
            MemoryAccess::None => {}
            MemoryAccess::Word(word) => {
                let (kind, read, write) = match entry.class {
                    Class::Load => ((entry.flags & 3) as usize, true, false),
                    Class::Ld => (3, true, false),
                    Class::Store => (4 + (entry.flags & 3) as usize, false, true),
                    Class::Sd => (7, false, true),
                    _ => unreachable!(),
                };
                instructions[kind] += 1;
                record(&mut accesses[kind], word.address, read, write);
            }
            MemoryAccess::Block(_) => {
                instructions[8] += 1;
                for word in 0..Hash::WORDS {
                    let is_output = (4..8).contains(&word);
                    record(
                        &mut accesses[8],
                        step.v1 ^ (8 * word as u64),
                        !is_output,
                        is_output,
                    );
                }
            }
            MemoryAccess::Ext(ext) => {
                instructions[9] += 1;
                for word in 0..Ext::LIMBS {
                    if let Limb::Memory(address) = Ext::limb(ext.pointers, ext.flags, word) {
                        let is_output = word >= 6;
                        let is_input = !is_output || ext.flags & Ext::ACCUMULATE != 0;
                        record(&mut accesses[9], address, is_input, is_output);
                    }
                }
            }
        }
    }
    assert_eq!(vm.output().unwrap(), run.expected);
    let stats = program.measure(&run.advice).unwrap();
    assert_eq!(stats.cycles() as u64, steps);
    println!(
        "baseline,committed_words={},padded_rows={}",
        stats.committed, stats.proven_rows
    );
    for (table, &rows) in stats.base_counts.iter() {
        println!("table,{},{rows},{}", table.name(), stats.counts[table]);
        if matches!(table.name(), "LOAD" | "LD") {
            let mut slots = table.spec().slots();
            let current = Clock::circuit(&slots);
            slots.retain(|&slot| slot != Clock::RAM_SLOT);
            let hypothetical = Clock::circuit(&slots);
            println!(
                "clock,{},{},{},{},{}",
                table.name(),
                current.k_log(),
                current.useful_bits(),
                hypothetical.k_log(),
                hypothetical.useful_bits()
            );
        }
    }

    let mut all = Cells::new();
    for map in &accesses {
        for (&address, count) in map {
            let row = all.entry(address).or_default();
            row.pulls += count.pulls;
            row.reads += count.reads;
            row.writes += count.writes;
        }
    }
    for kind in 0..10 {
        if kind < 8 {
            assert_eq!(
                accesses[kind].values().map(|c| c.pulls).sum::<u64>(),
                instructions[kind]
            );
        }
    }
    assert_eq!(
        accesses[8].values().map(|c| c.pulls).sum::<u64>(),
        instructions[8] * 16
    );
    let region = |address: u64| {
        if address < Region::RAM.base() {
            assert!(
                (Region::ADVICE.base()..Region::ADVICE.base() + (8 << p.log_advice()))
                    .contains(&address)
            );
            0
        } else if file_data
            .iter()
            .any(|r| address < r.end && address + 8 > r.start)
        {
            1
        } else {
            2
        }
    };

    println!(
        "workload={workload},cycles={steps},advice_supplied={},advice_capacity={},file_data={file_data:x?},output={:x?}",
        run.advice.len(),
        1 << p.log_advice(),
        run.expected
    );
    println!("instructions={instructions:?}");
    println!(
        "source,region,pulls,reads,writes,unique_touched,unique_read,unique_written,repeated_reads,reads_on_cells_never_written,unique_read_never_written"
    );
    for (source, cells) in SOURCES
        .into_iter()
        .zip(accesses.into_iter().chain(std::iter::once(all.clone())))
    {
        for (id, name) in REGIONS.into_iter().enumerate() {
            let mut sum = [0u64; 8];
            for (&address, count) in &cells {
                if id != 3 && region(address) != id {
                    continue;
                }
                let values = [
                    count.pulls,
                    count.reads,
                    count.writes,
                    1,
                    u64::from(count.reads > 0),
                    u64::from(count.writes > 0),
                    count.reads.saturating_sub(1),
                    if all[&address].writes == 0 {
                        count.reads
                    } else {
                        0
                    },
                ];
                for (total, value) in sum.iter_mut().zip(values) {
                    *total += value;
                }
            }
            let unique_candidate = cells
                .iter()
                .filter(|&(&address, c)| {
                    (id == 3 || region(address) == id) && c.reads != 0 && all[&address].writes == 0
                })
                .count();
            let columns = sum.map(|value| value.to_string()).join(",");
            println!("{source},{name},{columns},{unique_candidate}");
        }
    }
}
