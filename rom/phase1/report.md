# LeanVM #414 read-only memory feasibility

The largest measured opportunity is advice in leanDA. In the one-blob run, 262,145 advice reads represent 29.07% of the current data-memory bus accesses. Half of these reads come from the extension-field precompile. The signature guests have smaller candidates, and the hash control has almost none. These figures measure support for a separate lookup path. They provide no proving-time estimate.

## Upstream context

[Issue #414](https://github.com/leanEthereum/leanVM/issues/414) is open. Its only [comment](https://github.com/leanEthereum/leanVM/issues/414#issuecomment-5968841617) notes that jagged PCS changes the economics. The issue proposes moving immutable values from the timestamped memory bus to a table of address/value pairs with table-side multiplicities. Its requested cases are leanXMSS 400 signatures, leanSPHINCS 104 signatures, leanDA one blob and BLAKE2s 50,000 bytes. The issue timeline showed no linked PR implementing these ROM regions, and searches for a direct ROM PR returned no match. Relevant work covers the [RISC-V integration branch #277](https://github.com/leanEthereum/leanVM/pull/277), [table-side multiplicities #362](https://github.com/leanEthereum/leanVM/issues/362), [jagged commitments #389](https://github.com/leanEthereum/leanVM/pull/389), [an earlier XMSS sizing tradeoff #415](https://github.com/leanEthereum/leanVM/pull/415), and [the alternative Twist memory bus #601](https://github.com/leanEthereum/leanVM/pull/601). The latter is a different design. The measurements here use the timestamped, power-of-two-padded layout on upstream [riscv-exploration at 06e5c9cd6981103786f9d0a17324241b559a50d3](https://github.com/leanEthereum/leanVM/tree/06e5c9cd6981103786f9d0a17324241b559a50d3), verified against the upstream branch ref on 2026-12-01.

## Current memory and measurement

The interpreter fetches instructions from text at 0x1000_0000. Advice begins at 0x2000_0000 and RAM at 0x4000_0000. Data accesses resolve to aligned 64-bit cells in either of the latter two regions, both writable. Scalar accesses must satisfy the alignment of their own width and the region bounds. A subword load selects and extends bytes from the word. A subword store preserves the other bytes. The loader derives each region's active power-of-two size from ELF symbols. RAM starts with a public ELF image and zeros. Advice starts with the prover's supplied words and zero-fill in the interpreter. On the proof side its entire initial column is committed. Text has its own bytecode lookup. [Regions](https://github.com/leanEthereum/leanVM/blob/06e5c9cd6981103786f9d0a17324241b559a50d3/crates/leanvm_core/src/rv/region.rs#L27-L48) · [Loader](https://github.com/leanEthereum/leanVM/blob/06e5c9cd6981103786f9d0a17324241b559a50d3/crates/leanvm_core/src/rv/elf.rs#L74-L99) · [Interpreter address checks](https://github.com/leanEthereum/leanVM/blob/06e5c9cd6981103786f9d0a17324241b559a50d3/crates/leanvm_core/src/rv/machine.rs#L237-L263) · [Initial and final proof columns](https://github.com/leanEthereum/leanVM/blob/06e5c9cd6981103786f9d0a17324241b559a50d3/crates/leanvm_core/src/cpu/layout.rs#L110-L137)

Each data-memory access pulls a tuple containing its address, previous timestamp and old word and pushes its timestamped result. Loads write back the old value in the proof. The previous timestamps are checked against the row clock and its live bit. A precompile may make many accesses in one row. BLAKE2s uses 16 cells at base XOR 8k. Its 12 input words contribute to compression and its four old output words appear only in the memory snapshot before overwrite. EXT records all actual memory limbs, including the old destination. Its three output limbs are arithmetic inputs only for accumulation, and implicit high limbs of a base-field operand are register x0 accesses. [Bus tuples](https://github.com/leanEthereum/leanVM/blob/06e5c9cd6981103786f9d0a17324241b559a50d3/crates/leanvm_core/src/tables/bus.rs#L109-L125) · [Clock constraints](https://github.com/leanEthereum/leanVM/blob/06e5c9cd6981103786f9d0a17324241b559a50d3/crates/leanvm_core/src/tables/clock.rs#L80-L125) · [Trace recording](https://github.com/leanEthereum/leanVM/blob/06e5c9cd6981103786f9d0a17324241b559a50d3/crates/leanvm_core/src/cpu/execute.rs#L151-L191)

The scratch driver consumed each successful interpreter step, capped at 20 million instructions per case. All outputs matched the deterministic host references and the cycle totals matched stock Program::measure. The driver used the tracked workloads and checked-in guest ELFs. Host Rust was 1.98.1 on Apple ARM64 macOS 26.2. [Tracked workloads](https://github.com/leanEthereum/leanVM/blob/06e5c9cd6981103786f9d0a17324241b559a50d3/bins/leanvm/src/tracked.rs#L55-L63)

Reads below count scalar loads and precompile arithmetic input words. Writes count scalar stores and precompile results, including stores of the same value. The proof's old-value pull on a store or output overwrite does not count as a guest read. The data bus column counts one pull/write-back pair per access. An EXT accumulation slot can both read and write, so reads plus writes can exceed pairs. A repeated read is any read of a word after its first read in the same run. Unique addresses are eight-byte cells, even for subword operations. Register traffic, instruction fetches, seed and finalization tuples, and padding are outside the dynamic access counts.

The ELF linker merges rodata, data and GOT in RAM, so the existing artifacts do not designate a separate constant region. “File RAM” covers words overlapping file-backed non-text PT_LOAD bytes. Its never-written subset is a candidate for further static inspection, with some writable static storage also in the segment. “Other RAM” includes stack and non-file-backed cells, including zero-filled storage. The measurement does not derive an exact stack/heap partition from addresses. [Guest linker script](https://github.com/leanEthereum/leanVM/blob/06e5c9cd6981103786f9d0a17324241b559a50d3/sdk/link.ld#L5-L24)

## Measured access counts

| Workload | Region | Bus pairs | Reads | Writes | Unique touched | Unique read | Unique written | Repeated reads |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| leanXMSS 400 | Advice | 64,407 | 64,407 | 0 | 62,007 | 62,007 | 0 | 2,400 |
| | File RAM | 2,039 | 2,026 | 13 | 26 | 26 | 13 | 2,000 |
| | Other RAM | 1,367,441 | 863,667 | 503,774 | 167 | 165 | 167 | 863,502 |
| leanSPHINCS 104 | Advice | 65,422 | 65,422 | 0 | 64,590 | 64,590 | 0 | 832 |
| | File RAM | 1,703 | 1,690 | 13 | 33 | 33 | 13 | 1,657 |
| | Other RAM | 1,284,669 | 793,853 | 490,816 | 162 | 153 | 162 | 793,700 |
| leanDA 1 | Advice | 262,145 | 262,145 | 0 | 131,073 | 131,073 | 0 | 131,072 |
| | File RAM | 60 | 47 | 13 | 25 | 25 | 13 | 22 |
| | Other RAM | 639,438 | 365,869 | 371,873 | 5,162 | 1,062 | 5,162 | 364,807 |
| BLAKE2s 50,000 bytes | Advice | 1 | 1 | 0 | 1 | 1 | 0 | 0 |
| | File RAM | 39 | 25 | 14 | 23 | 23 | 13 | 2 |
| | Other RAM | 104,795 | 30,517 | 74,278 | 57 | 57 | 57 | 30,460 |

| Workload | Cycles | Scalar loads | Scalar stores | BLAKE2s pairs | EXT pairs | Total data pairs | Current committed words |
|---|---:|---:|---:|---:|---:|---:|---:|
| leanXMSS 400 | 768,713 | 236,464 | 272,575 | 924,848 | 0 | 1,433,887 | 39,074,504 |
| leanSPHINCS 104 | 969,940 | 197,617 | 269,713 | 884,464 | 0 | 1,351,794 | 45,857,480 |
| leanDA 1 | 643,615 | 199,761 | 207,274 | 265,232 | 229,376 | 901,643 | 29,058,880 |
| BLAKE2s 50,000 bytes | 703,470 | 21,147 | 71,160 | 12,528 | 0 | 104,835 | 35,822,952 |

The CSVs give width-by-region counts. All signature and hash scalar loads were eight-byte loads. DA had 48 one-byte loads and 199,713 eight-byte loads. XMSS and SPHINCS had 64,800 and 32,136 four-byte stores respectively, with their remaining stores eight bytes wide. DA stores were all eight bytes wide. The hash guest made 50,000 one-byte and 21,160 eight-byte stores. The current leanDA guest reads the dual and blob from advice, unlike a design that embeds the dual as public constants. Its 32,768 EXT instructions pull four advice words and three writable accumulator words each. Its other 131,073 advice reads are scalar loads. [leanDA guest](https://github.com/leanEthereum/leanVM/blob/06e5c9cd6981103786f9d0a17324241b559a50d3/programs/leanda/guest/src/main.rs#L13-L27) · [EXT caller](https://github.com/leanEthereum/leanVM/blob/06e5c9cd6981103786f9d0a17324241b559a50d3/programs/leanda/guest/src/lib.rs#L168-L182)

## Candidate counts and pricing bounds

| Workload | Advice reads | Additional reads to never-written file RAM | Combined as % of reads / bus pairs |
|---|---:|---:|---:|
| leanXMSS 400 | 64,407 | 2,012 across 13 cells | 7.14% / 4.63% |
| leanSPHINCS 104 | 65,422 | 1,676 across 20 cells | 7.79% / 4.96% |
| leanDA 1 | 262,145 | 33 across 12 cells | 41.74% / 29.08% |
| BLAKE2s 50,000 bytes | 1 | 10 across 10 cells | 0.036% / 0.010% |

These are observed counts of reads that could move if the cells are immutable under a validated region contract. The run alone cannot prove that contract. The candidate set assumes every eligible EXT input can be routed independently while its destination stays on the mutable bus. A scalar-only optimization captures 131,073 advice reads in DA. Hash blocks still generate their runtime RAM reads and writes.

Two counterfactuals indicate what exact costing needs to include.

1. With the existing dense advice size N, the current layout commits an initial, final and timestamp word per cell. A design keeping the initial word and charging one multiplicity word per cell removes one net dense column in this isolated accounting model. This is 65,536 words for either signature case, 262,144 for DA and 8,192 for the hash case, or roughly 0.168%, 0.143%, 0.902% and 0.023% of current committed words respectively before stack placement, new columns and other costs. A multiplicity producer still does work across its domain and the binary blocks needed to represent counts. [Current column heights](https://github.com/leanEthereum/leanVM/blob/06e5c9cd6981103786f9d0a17324241b559a50d3/crates/leanvm_core/src/cpu/layout.rs#L294-L300) · [Existing lookup producer sizing](https://github.com/leanEthereum/leanVM/blob/06e5c9cd6981103786f9d0a17324241b559a50d3/crates/leanvm_core/src/cpu/layout.rs#L148-L181)
2. Removing just the memory predecessor slot from the existing scalar LOAD/LD clock circuit reduces useful positions from 439 to 335, but leaves k_log at 9. This is a local circuit experiment using the existing circuit builder, before any ROM dispatch or table design. As a separate row-split illustration, the baseline LD height is 262,144 for the three main workloads and 32,768 for the hash control. Subtracting the observed candidate LD rows yields 170,049 (XMSS), 130,523 (SPHINCS), 68,635 (DA) and 21,140 (hash), ignoring filler interactions. Only SPHINCS crosses a height boundary in this illustration. Advice alone would leave its LD at 132,195, above 131,072. A separate ROM LD table would itself require padding. This example therefore does not establish a net reduction.

No proof was generated. Counts describe one deterministic successful execution per workload and do not predict new committed size, proving time or verifier cost. Exact pricing needs the ROM consumer and producer layouts, support for mixed EXT operand regions, real padding and stack placement, and lookup/GKR/PCS costs at the resulting dimensions. A jagged layout needs separate pricing.

## Security requirements

- Bind every ROM route to a program-declared, aligned address range with one canonical region per address. Bind the range, values and interpretation to the program statement for public constants, and bind a single advice initialization column before lookup challenges for prover-supplied values. Advice remains existential input and guest validation stays necessary.
- Prove region and alignment selection for all memory operations. A ROM address is excluded from the mutable seed/finalize relation and every live write to it fails, including scalar partial-word stores and BLAKE2s/EXT output limbs. A mixed EXT row has to retain the read/write relation for its accumulator. Cover address wraparound, aliases, data-dependent region selection and subword extraction.
- Enforce table-side multiplicities with a sound binary-field lookup argument and an appropriate degree and soundness budget for added producer blocks. Use a domain separator and constrain the live/padding selector so inactive rows do not consume a real ROM entry or supply a real access. In the current protocol, padding works by canceling timestamped tuples. That argument needs an explicit counterpart for lookups.
- Keep the decoder, loader, interpreter, prover, native and recursive verification, transcript/specification and proof format in agreement. With any advice privacy mode, account for multiplicity witnesses, openings and public shape. Dynamic no-write observations are inputs to a feasibility decision. They cannot substitute for store constraints or prove equivalence for other inputs.

## Reproduction artifacts

Run `bash reproduce.sh` beside `measure.rs`. It checks out the exact upstream revision in a new temporary directory, pins Rust 1.98.1, exposes existing event types in that checkout, and uses an isolated driver. Its two dev-dependency edges reference workspace crates already in the lockfile. No prover, verifier, or guest behavior is changed. The measured stdout is saved under `results/`.
