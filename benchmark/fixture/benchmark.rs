use leanvm::{CircuitId, Output, Program, Prover, Rate, TableId};
use std::{fs, path::Path, time::Instant};

#[global_allocator]
static ALLOCATOR: bench::Jemalloc = bench::Jemalloc;

fn main() {
    let mut args = std::env::args_os().skip(1);
    let output_path = args.next().unwrap();
    let foreign = args.next();
    let case = leanda_host::blobs(1);
    let code = Program::from_elf(leanda_host::ELF).unwrap();
    let prover = Prover::new(Rate::new(1).unwrap());
    let shape = CircuitId::clock(TableId::EXT);
    let measured = code.measure(&case.advice).unwrap();
    let start = Instant::now();
    let result = prover.prove(&code, &case.advice).unwrap();
    let elapsed = start.elapsed().as_secs_f64();
    let peak = bench::peak_rss_bytes();
    assert_eq!(result.output, Output::new(case.expected));
    assert_eq!(measured.committed, result.stats.committed);
    assert_eq!(measured.counts, result.stats.counts);
    let proof_bytes = result.proof.to_bytes();
    let decoded = leanvm::Proof::from_bytes(&proof_bytes).unwrap();
    code.verify(result.output, &decoded).unwrap();
    if let Some(foreign) = foreign {
        assert!(matches!(leanvm::Proof::from_bytes(&fs::read(foreign).unwrap()),
            Err(leanvm::DecodeError::UnsupportedVersion { .. })));
    }
    fs::write(Path::new(&output_path), &proof_bytes).unwrap();
    println!("threads,clock_positions,stride,ext_rows,cycles,placed,lane_words,prove_seconds,peak_rss_bytes,proof_bytes");
    let placed = result.stats.committed;
    let pcs_words = code.__issue414_lane_words(&result.stats);
    println!("{},{},{},{},{},{},{},{elapsed:.6},{},{}", parallel::num_threads(), shape.circuit().useful_bits(),
        1 << shape.stride_log(), result.stats.counts[TableId::EXT], result.stats.cycles(), placed,
        pcs_words, peak, proof_bytes.len());
}
