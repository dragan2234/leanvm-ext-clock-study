# LeanVM #414 Phase 3 — crossing the EXT clock boundary

**GO for the circuit-level optimization. NO-GO for the full advice-ROM prototype.** A scratch gate-list check reduces the shortened EXT clock from 2,078 to **1,844 positions**, retaining every remaining timestamp check and the full EXT flag semantics. Exposing the clock's live bit for ROM routing brings it to **1,908 positions**, still a 32-word stride. The most concrete full ROM layout priced here saves **781,695 placed words (2.69%)** on leanDA 1 versus pinned upstream. A narrower EXT clock with the existing ordered memory bus is cheaper in this model. No proving-time comparison was run.

Source revision is upstream `riscv-exploration` at `06e5c9cd6981103786f9d0a17324241b559a50d3`. Phase 2's `da1` row counts, plain witness layouts and scope are unchanged. The study reran no guest executions, and the only Rust additions were test modules in a scratch checkout. [Issue #414](https://github.com/leanEthereum/leanVM/issues/414) · [Pinned source](https://github.com/leanEthereum/leanVM/tree/06e5c9cd6981103786f9d0a17324241b559a50d3)

## Exact inventory of the 2,078 positions

After removing advice lanes `a_0,a_1,a_2,b_0`, the timestamp slots are `[0,1,3,8,9,10,11,12]`. They cover the three address registers, the two x0 high limbs of base-field `b` in this workload, and the three ordered accumulator limbs. The shortened clock still uses the generic EXT address and flag circuit. In particular, it computes all six offset outputs, including the conditional `b+8` and `b+16` outputs. [Slot numbering](https://github.com/leanEthereum/leanVM/blob/06e5c9cd6981103786f9d0a17324241b559a50d3/crates/leanvm_core/src/tables/clock.rs#L43-L59) · [Limb mapping](https://github.com/leanEthereum/leanVM/blob/06e5c9cd6981103786f9d0a17324241b559a50d3/crates/leanvm_core/src/rv/semantics/ext.rs#L63-L88) · [Phase 2 extraction](phase2/layout.txt)

| Component | Original EXT | After omitting four advice slots |
|---|---:|---:|
| Reserved input and output ports | 1,664 | 1,408 |
| Constant wire | 1 | 1 |
| Per-slot timestamp comparison carry products | 455 | 302 |
| Ordering and live-bit aggregation products | 24 | 16 |
| Address increment carry products | 351 | 351 |
| Tail positions for step and gated address outputs | 0 | 0 |
| **Positions before power-of-two padding** | **2,495** | **2,078** |
| **Padded width / packed stride** | **4,096 / 64 words** | **4,096 / 64 words** |

To reproduce the arithmetic:

- The shortened clock reserves 13 input words `(ts, 8 × prev, 3 pointers, flags)` and 9 output words `(step, 2 flags, 6 addresses)`. Every port rounds to 64 positions, including the one-bit flag outputs. That gives `22 × 64 = 1,408`, plus the constant. `useful_bits` includes reserved port positions that are structural zero. It is a length, not a gate count. [Port allocation and constant](https://github.com/leanEthereum/leanVM/blob/06e5c9cd6981103786f9d0a17324241b559a50d3/crates/flock/src/circuit.rs#L142-L178)
- A timestamp comparison propagates the carry of `current + !previous` through bits 0–39. The five low bits of `current` are the fixed slot number. For a nonzero slot, the low-zero prefix creates no product, and the first set bit's OR with zero is also free. There is then one product per remaining bit. Slot zero starts using products at bit 5. The remaining eight slots therefore contribute `35 + 39 + 39 + 36 + 39 + 38 + 39 + 37 = 302`. The aggregation adds seven ANDs for the ordered conjunction, seven OR products for live-bit disagreement, and two products for the final fail decision. The step's remaining products use the preallocated step output. [Clock comparator and step](https://github.com/leanEthereum/leanVM/blob/06e5c9cd6981103786f9d0a17324241b559a50d3/crates/leanvm_core/src/tables/clock.rs#L80-L135)
- Each pointer adds `2^3` and `2^4`. The first carry for each addition copies one input bit. There are respectively 59 and 58 ordinary products to propagate the remaining carries, since the carry out of bit 63 is discarded. Three pointers give 351. Gating the two high-`b` address words uses `and_output` directly in their reserved outputs. [EXT outputs](https://github.com/leanEthereum/leanVM/blob/06e5c9cd6981103786f9d0a17324241b559a50d3/crates/leanvm_core/src/rv/semantics/ext.rs#L126-L151) · [Constant incrementer](https://github.com/leanEthereum/leanVM/blob/06e5c9cd6981103786f9d0a17324241b559a50d3/crates/leanvm_core/src/rv/semantics/ext.rs#L215-L232) · [Product placement](https://github.com/leanEthereum/leanVM/blob/06e5c9cd6981103786f9d0a17324241b559a50d3/crates/flock/src/circuit.rs#L228-L269)

`finish()` pads the position count to a power of two. Packing divides the padded count by 64. Thus 2,078 misses the 32-word boundary by 30 positions. [Circuit padding](https://github.com/leanEthereum/leanVM/blob/06e5c9cd6981103786f9d0a17324241b559a50d3/crates/flock/src/circuit.rs#L279-L290) · [Stride rule](https://github.com/leanEthereum/leanVM/blob/06e5c9cd6981103786f9d0a17324241b559a50d3/crates/leanvm_core/src/tables/circuits.rs#L121-L134)

## Candidates

| Candidate | Net positions removed from 2,078 | Result | Complexity and conditions |
|---|---:|---:|---|
| Pack the two flag outputs into one word | 64 | 2,014 | Medium. Gate list still derives both bits from the authenticated flag input. Table openings need to expose the two bit slices as separate Boolean coordinates. Using the packed word as either flag would change the relation. |
| Store carry masks for `a` and `c` in their existing output ports | 234 | 1,844 | Medium. Replace four internal carry chains plus output copies with the same carries placed directly in the four output ports. Reconstruct addresses with field addition of pointer and mask. Retain generic `b` outputs, flags, and all remaining history checks. |
| Carry masks plus a clock live-bit output | 170 | 1,908 | Medium at the clock level. The extra output charges 64 positions. Quadratic EXT table coordinates can consume that authenticated bit to gate ROM tuples without allocating a second packed EXT witness. |
| Fixed base-and-accumulate selector with x0 reads retained | 437 | 1,641 | Higher. Fix both selector bits through the decoded bytecode, replace the two high-`b) addresses by constant zero, and leave the x0 ordering checks in the clock. The omitted (5 × 64) port positions and 117 products are redundant for this authenticated mode. Keep a generic path wherever other selectors are admitted. |
| Remove only the two known-zero x0 accesses | 207 | 1,871 | Phase 2 option. Requires binding the base selector and replacing both old limb values by zero in the table relation. The generic method above crosses without this change to the access relation. |

For a carry mask `m` produced when adding a constant (2^k), the sum satisfies `q = p XOR m`. Bit (k) of `m` is one, lower bits are zero, and higher bits are the ripple carries. For each higher bit the same product is still proved. `and_output` places the carry in the reserved output rather than in an extra position. In the binary field, the bus can recover the address as `Col(pointer) + Col(mask)`. This preserves wraparound and alignment behavior by construction. There is no lost check and no assumption that any pointer bits are zero. The generic method leaves `b` alone because its upper two addresses are conditional on `base`. [Binary-field address coordinates](https://github.com/leanEthereum/leanVM/blob/06e5c9cd6981103786f9d0a17324241b559a50d3/crates/leanvm_core/src/bus/coord.rs#L13-L44)

Sharing the raw carry tail for `p+8` and `p+16` without changing the ports does not remove the per-bit work in this recurrence. The former carry equals the latter times bit 3 for upper positions, so an additional multiplication is still needed to recover it. The carry-mask layout saves witness **positions** by colocating intermediates with outputs. Skipping comparisons because an honest trace usually orders them, or counting port padding as arbitrary free witness storage, would require a new constraint argument. Neither is priced.

The Rust checks reproduced both stock widths and built the proposed gate lists. Across 4,096 samples spanning all flag values, edge pointers, wraparound, and clock or predecessor inputs, both generic rewrites matched the shortened reference after decoding their outputs. The 1,024 fixed-selector samples also checked the specialized outputs. A separate 900-case test checked the fused ROM LD arithmetic and masking. These are gate-list/reference checks. They did not exercise prover/verifier integration.

## Routing and full leanDA cost

**EXT route.** A ROM pull can use `(domain, live, live × address, live × value)`. With `live=0` it becomes the designated dummy tuple. The addresses of `a_1,a_2` can use the sum of `live × pointer` and `live × mask`, which remains degree two. EXT has no separate class circuit and already uses quadratic table forms. The existing `Coord::Prod` and `Coord::Sum` representations give a direct way to specify these coordinates, with `live` bound to the clock. This budgets no extra committed mask columns and keeps the 32-word clock. No claim is made about the resulting sumcheck or leaf-generation time. Plain LD has a class circuit and its bus coordinates are expected to be linear, so the same shortcut is not assumed for it. [EXT table specification](https://github.com/leanEthereum/leanVM/blob/06e5c9cd6981103786f9d0a17324241b559a50d3/crates/leanvm_core/src/tables/spec.rs#L338-L364) · [Linear-only tables](https://github.com/leanEthereum/leanVM/blob/06e5c9cd6981103786f9d0a17324241b559a50d3/crates/leanvm_core/src/tables/table.rs#L131-L156) · [Quadratic bus reduction](https://github.com/leanEthereum/leanVM/blob/06e5c9cd6981103786f9d0a17324241b559a50d3/crates/leanvm_core/src/bus/decompose.rs#L110-L126)

**Scalar route.** The tested fused ROM LD circuit retains both ordered register accesses and combines the existing wrapping-address addition with a clock and address/value output masking. Its size is **782 positions**, padded to 1,024 or 16 words. The load's input cell still aliases the register destination value, so moving it into this circuit eliminates its standalone word. The fused circuit replaces both the 8-word clock and the 4-word address-adder witness. Under the same Phase 2 register layout, the core row cost moves from `4 + 8 + 4 = 16` to `3 + 16 = 19` words, excluding shared register packing. That charges **393,312** incremental words over 131,104 padded ROM LD rows. Table wiring must bind the same `pc`, `imm`, register fields and value as the original decoded LD. A live misaligned or out-of-range address has no table match. A padding address matches only the dummy tag. [Original LD semantics and adder](https://github.com/leanEthereum/leanVM/blob/06e5c9cd6981103786f9d0a17324241b559a50d3/crates/leanvm_core/src/rv/semantics/memory.rs#L284-L296) · [Register-output alias](https://github.com/leanEthereum/leanVM/blob/06e5c9cd6981103786f9d0a17324241b559a50d3/crates/leanvm_core/src/tables/columns.rs#L340-L348) · [Commitment sources](https://github.com/leanEthereum/leanVM/blob/06e5c9cd6981103786f9d0a17324241b559a50d3/crates/leanvm_core/src/cpu/layout.rs#L383-L419)

All ROM cases below are the advice-only Phase 2 **scalar plus precompile** scenario. They include 262,144 dense advice multiplicity words, retained `AdvInit`, one padding multiplicity word, 32,768 EXT rows, and the stock RAM and register commitments. Without overflow splitting, the 131,073 ROM LD rows pay for 262,144 padded rows. With splitting they pay for 131,072 plus a 32-row overflow floor. The model keeps the 131,072-row remaining mutable LD table, bytecode multiplier growth from 4,096 to 8,192 for overflow, filler jumps and Phase 2's same-height register packing. It keeps the same table shapes when moving routing into clock/table logic. No constant-region reads are moved.

| Design | Placed words | Change vs pinned | Lane-rounded words |
|---|---:|---:|---:|
| Pinned ordinary memory | 29,058,880 | — | 29,360,128 |
| Phase 2 guarded ROM, single LD table | 34,170,689 | +17.59% | 34,603,008 |
| Narrow EXT, single ROM LD table, routing priced at zero | 29,976,385 | +3.16% | 30,408,704 |
| Narrow EXT and overflow, separate guards for EXT and LD | 29,981,281 | +3.17% | 30,408,704 |
| Overflow, quadratic EXT route, separate LD guard | 28,932,705 | −0.43% | 29,360,128 |
| Overflow, quadratic EXT route, fused LD | **28,277,185** | **−2.69%** | **28,311,552** |
| Same fused layout, materialized private producer powers | 32,995,777 | +13.55% | 33,030,144 |
| Narrow EXT with **no ROM**, fixed selector and carry masks | **28,010,304** | **−3.61%** | **28,311,552** |

The no-ROM comparison uses all 12 timestamp slots. The scratch circuit combining fixed-selector specialization and carry masks is **1,824 positions**. The pinned leanDA ELF contains one EXT instruction, at `0x10000190`, with selector 3 (base and accumulate). The cost assumes a per-program specialized shape selected by the authenticated decoded instruction, with no added live fallback table in this workload. This is circuit/layout evidence, not a claim that the current upstream verifier implements the specialization. The full ROM route remains **266,881 placed words larger** under the same costing assumptions and ties at lane granularity. [ELF check](check-elf.py) · [Shape output](shapes.txt) · [Cost output](costs.csv)

**Private producer caveat.** The 19-bit count bound still budgets 4,980,755 added producer leaf positions across advice and dummy tables before removing any old bus blocks. The pinned producer verifier expects public coordinates. This study reuses Phase 2's conditional private-coordinate model, where Boolean-table Frobenius transforms are authenticated by openings of the existing advice commitment at inverse-Frobenius points. The alternative materialization price adds `18 × 262,144 = 4,718,592` words. Neither the extra openings nor their recursive verifier costs are measured. A prototype also needs domain separation, immutable-image binding, complete exclusion of writes from ROM, inert padding, and a revised degree/grinding ledger. [Public producer limitation](https://github.com/leanEthereum/leanVM/blob/06e5c9cd6981103786f9d0a17324241b559a50d3/crates/leanvm_core/src/bus/decompose.rs#L14-L41) · [Producer degree accounting](https://github.com/leanEthereum/leanVM/blob/06e5c9cd6981103786f9d0a17324241b559a50d3/crates/leanvm_core/src/bus/layout.rs#L81-L141)

## Break-even and decision

The narrow-clock, overflow-ROM starting cost is **27,883,873 placed words** before extra routing and extra private-producer witness words. This already includes the ordinary dense lookup multiplicities. If `R` and `L` are additional placed routing and lookup witness words, the total is `27,883,873 + R + L` under the fixed table sizes.

| Target | Maximum combined `R + L` | Remaining after pricing fused LD routing |
|---|---:|---:|
| Tie pinned placed words | 1,175,007 | 781,695 |
| At least one fewer PCS lane than pinned | 951,967 | 558,655 |
| Tie the narrower no-ROM cost | 126,431 | Already over by 266,881 |
| Phase 2's 5% placed-word gate versus pinned | Not reachable at this starting cost | Starting cost already exceeds target by 277,937 |

These budgets apply to placed words only. They give no break-even time for more GKR leaves, additional openings, extra verification work, or recursion. Cost surfaces change if table shapes or the PCS exponent change.

**NO-GO** on integrating ROM now. The 30-position problem is solvable. The modeled gain against pinned upstream is modest, the smaller ordered-memory clock costs less at the same PCS lane count, and the advice producer still requires protocol work. The standalone EXT clock representation is the better next candidate for a separate proof-level evaluation.

## Reproduce

`bash reproduce.sh` fetches the pinned commit into a new temporary checkout, confirms the EXT instruction in the ELF, runs the two gate-list tests with Rust 1.98.1, regenerates Phase 2's saved baseline from the bundled CSVs, and compares the Phase 3 outputs. No guest or proof runs are required. To recalculate only arithmetic, run `python3 cost-phase3.py` beside `shapes.txt`. [Gate-list checks](check-ext.rs) · [Fused LD check](check-ld.rs) · [Cost model](cost-phase3.py)
