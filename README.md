# LeanVM EXT clock study

A reproducible investigation of [LeanVM issue #414](https://github.com/leanEthereum/leanVM/issues/414) on `riscv-exploration`, anchored to [`06e5c9cd`](https://github.com/leanEthereum/leanVM/commit/06e5c9cd6981103786f9d0a17324241b559a50d3).

## Findings

- **ROM.** One leanDA blob made 262,145 advice reads, 29.07% of data-memory bus accesses. The guarded advice ROM model for scalar and precompile reads increased placed words by 17.59% under the pinned padded layout. Removing four advice predecessor ports left 2,078 clock positions, above the 2,048 cutoff. Jagged PCS and cheaper private lookups could change the result. See the [counts](rom/phase1/report.md) and [cost model](rom/phase2/report.md).
- **Ordered memory.** Packing carry bits into the six existing offset output ports reduced the EXT clock from 2,495 to 1,952 positions and its stride from 64 to 32 words. One-blob leanDA used 3.38% fewer placed committed words, 3.57% fewer PCS lane-rounded words and 3.84% less median peak RSS. See the [implementation patch](patches/review.patch).
- **Timing.** The original six pairs showed a 10.42% slowdown by the ratio of medians. With the same binaries, the 30-pair rerun had a median paired change in proving time of −4.64% (95% two-pair block-bootstrap interval [−5.70%, −3.28%]). The original slowdown remains unexplained. Both experiments used one Apple M1 Pro, one workload and one build configuration. See the [raw timings, profiles and analysis](benchmark/report.md).

The Boolean carry constraints reconstruct wrapping addresses. The existing bus still binds the address, previous and current timestamp, and value of each access. All 12 ordered slots, liveness checks and four EXT modes remain. This is a review of the affected constraints and their tests. The packed witness and constraints change the proof format, so the patch bumps the proof envelopes and transcript domains. See the [technical review](review.md).

## Reproduce

```bash
shasum -a 256 -c SHA256SUMS
bash verify-data.sh
bash check-release.sh
```

The first two commands verify the archive and recompute the results from the bundled data. The third applies the review patch in a scratch checkout and runs formatting, Clippy, release tests and the proof-version smoke test. It uses Git and Rust 1.98.1 with rustfmt and Clippy.

On Apple ARM64 macOS, run `bash benchmark/reproduce.sh` to rebuild and rerun the timing experiment. It applies the exact [timed patch](patches/measured.patch), before an equivalent lint cleanup and specification edits. See [reproduction notes](reproduction.md) for toolchain aliases, the ROM scripts and verification limits.

Codex assisted with the investigation, implementation, analysis and writing. LeanVM-derived source retains its [MIT](LICENSE-MIT) or [Apache 2.0](LICENSE-APACHE) licensing.
