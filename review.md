# Final review of the standalone EXT clock patch

**Scope.** Ordered memory on `riscv-exploration`, pinned at `06e5c9cd6981103786f9d0a17324241b559a50d3`. GitHub reported that exact branch tip when checked for this review. The timed commit is its child `02714391baafa3619f581c6d374fcd15ce7840ea`. The proposed diff adds a Clippy-mandated `Option::map_or_else` rewrite and corrects stale protocol documentation that still described three EXT identities instead of five. No other implementation changes were made during review. [Pinned baseline](https://github.com/leanEthereum/leanVM/commit/06e5c9cd6981103786f9d0a17324241b559a50d3) · [Review follow-up](patches/review-follow-up.patch)

## Constraint review

### Wrapping addresses and witness binding

For each pointer `p` and offset `2^s`, where `s=3` or `4`, let `m` be the committed output mask. Its bits below `s` are forced to zero by empty gate rows. At `s` the circuit copies its constant one, at `s+1` it copies `p[s]`, and for `s+2 ≤ j ≤ 63` the mask bit is `p[j−1] × m[j−1]`. These product gates write to the reserved output slots and remain constrained by Flock. There is no bit 64 in a 64-bit word. Discarding the carry out matches the interpreter's `wrapping_add`. XOR of the pointer and mask reconstructs all bits of the address, including the original low three alignment bits. The interpreter's unchanged bounds and alignment checks and the ordered bus's address domain still apply. A carry test at the top of the word verifies the modular calculation. It does not represent memory allocated near `u64::MAX`.

The three pointer words and six masks are packed clock ports, routed to claims on the same committed witness the bus uses. The computed words in the prover's temporary column view are not independent verifier inputs. `Ext::clock_witness` computes the native mask and fills the same gate operands `A·z` and `B·z` as the circuit. The pointer itself is tied to the corresponding ordered register access. Relevant paths in the patched tree are `crates/flock/src/circuit.rs:254`, `crates/leanvm_core/src/rv/semantics/ext.rs:82` and `:111`, `crates/leanvm_core/src/tables/fill.rs:217`, `crates/leanvm_core/src/tables/spec.rs:339`, and `crates/leanvm_core/src/cpu/witness.rs:112`. [Source diff](patches/review.patch)

### Mode selection and memory ordering

Each selector is a committed base-field value constrained by `x²+x=0`. In a field, its only roots are 0 and 1. With those constraints, `acc + F64(2) × base` is the four distinct encodings in the decoded bytecode lookup. `F64(2)` is a basis element, the word encoding with bit 1 set. Without Booleanity, non-Boolean values could have the same reconstructed selector. The unit test explicitly exercises that case. The modes remain as follows.

| Mode | Flags | Result | High limbs of operand b |
|---|---:|---|---|
| `extmul` | 0 | `a × b` | Real memory at the reconstructed addresses |
| `extmac` | 1 | `c + a × b` | Real memory at the reconstructed addresses |
| `extmulk` | 2 | `a × b₀` | Ordered reads of register `x0` |
| `extmack` | 3 | `c + a × b₀` | Ordered reads of register `x0` |

The two conditional addresses are `(1+base)(p+m)` and their separator selects memory or registers with the same bit. At `base=1`, both addresses are register zero. Their pushes preserve their pulled values, and the bytecode forbids changes to register zero, so the limbs are constrained to zero by the register bus. At `base=0`, the same slots use the wrapping memory addresses. The arithmetic identities still constrain all three destination limbs, with the old destination contributing exactly when `acc=1`.

`Clock::builder` is unchanged. The 12 slots are unchanged, `[0,1,3,4,5,6,7,8,9,10,11,12]`. Every paired access uses the same separator and address on both sides, pulls its previous timestamp and pushes at the current clock XOR its slot. The live comparisons, live-bit agreement, row advancement and final state checks remain in the ordered bus. Operand reads still precede destination writes, including aliasing between inputs and outputs. Honest padding has zero clock, pointers, limbs and selectors. Offset addresses can be 8 or 16, but each padding pull and push has the same address and value, and both timestamps equal its slot because the row clock is zero. Non-live padding cannot match live accesses, and the five table identities apply to padding too. Relevant paths are `crates/leanvm_core/src/tables/table.rs:53`, `:206`, `:281`, and `:328`, `crates/leanvm_core/src/tables/bus.rs:109`, and `crates/leanvm_core/src/tables/clock.rs:80`. [Source diff](patches/review.patch)

The highest degree of a bus coordinate in its row columns remains two, and the table sumcheck still has individual degree three including its equality weight. The two new identities are weighted by the next powers of the same challenge. The prover's batch and the generic verifier batch obtain the same ordered identity list from `ClassTable::identities`. Native, recorded ZK and recursive paths therefore agree on the new identities and on which bus columns the PCS must bind. The documented batching error bound changes from `(3τmax + 5)/|E|` to `(3τmax + 7)/|E|` before the PCS list union. At `τmax ≤ 32` and list size at most `2^12`, it still meets the existing conservative 172-bit figure for that stage. The bus factor count and caps were not relaxed. Relevant paths are `crates/leanvm_core/src/cpu/batch.rs:54`, `:101`, `:245`, and `doc/leanvm/body/05-arithmetization.tex:174` plus the soundness ledger in section 08. This is a source review of the affected relation and bounds.

### Proof compatibility

| Kind | Wire envelope version | Transcript domain change | Readers and writers |
|---|---|---|---|
| Plain | `LVMP` 17 → 18 | `leanvm/rv64im-proof/blake2s-duplex/gf2-192/v2` → `v3` | Prover, native verifier and recursive rows use `Program::session` |
| Zero-knowledge | `LVMZ` 1 → 2 | `leanvm/rv64im-zk-proof/blake2s-duplex/gf2-192/v1` → `v2` | ZK prover, native recorder and recursive rows use `Program::zk_session` |
| Tree | `LVMT` 19 → 20 | `leanvm-tree-16` → `leanvm-tree-17` | Node prover, native verification and recursive tree circuits use `Design::session` |

The envelope functions are shared between serialization and deserialization. The public program digest domain is unchanged. The node reduction tag is unchanged and its session is derived from the new tree session, so the new tree domain also reaches reduction transcripts. Source references are `crates/leanvm_core/src/cpu/proof.rs:28`, `crates/leanvm_core/src/cpu/program.rs:49`, `:246` and `:379`, `crates/leanvm_core/src/cpu/zero_knowledge.rs:60` and `:120`, `crates/leanvm_core/src/rec/verifier/riscv.rs:56`, `crates/leanvm_core/src/rec/tree/design.rs:287` and `:619`, `crates/leanvm_core/src/rec/tree/mod.rs:792`, and `crates/leanvm_core/src/rec/tree/proof.rs:30`. Phase 3 checked reciprocal rejection using real plain proofs. The separate [header smoke test](fixtures/proof-versions.rs) exercises all three old wire version numbers and uses header-only specimens to prove rejection occurs before body decoding. Full ZK and tree round trips are covered by the release suites.

## Minimality

The implementation affects the EXT clock, its table columns and tuple expressions, and the shared authoring points for versions. The generic bus, clock, PCS and verifier algorithms are unchanged. The specification edits bring the word counts, constraint count, challenge powers, padding and transcript documentation into line with the code. There are no dependency changes, guest binary changes, routing changes, benchmark changes or unrelated refactors in the patch. The final review adds no further optimization.

## Checks

The verification script in this bundle builds the exact review patch and runs formatting, strict Clippy and the release workspace suite. The timing bundle records performance for the original optimized commit, before the equivalent lint rewrite and documentation changes. [Release checks](check-release.sh) · [Measured results](benchmark/report.md)

| Check | Result on Apple ARM64 with Rust 1.98.1 |
|---|---|
| `cargo fmt --all -- --check` and `git diff --check` | Passed |
| `cargo clippy --locked --release --workspace --all-targets -- -D warnings` | Passed |
| Strict CLI Clippy with `--features system-alloc` | Passed |
| `cargo test --locked --release --workspace` | 520 passing results, zero failures, four ignored as marked by the repository |
| Public proof envelope smoke test | Passed for all three previous versions |
| Recomputed benchmark analysis and both ROM cost models | Matched the bundled outputs |

The workspace release run includes 255 core unit tests and the verifier integration test that exercises all four EXT modes with aliased operands. The extra envelope test was compiled against the release library. ACT4 conformance is one of the ignored suites and requires generated ELFs. The LaTeX specification was reviewed against the implementation, but was not built because `latexmk` was unavailable locally. Linux and x86-64 CI checks were outside this local run.
