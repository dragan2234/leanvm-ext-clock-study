# Reproduction notes

## Verify the recorded data

Run from the repository root with Bash, Python 3 and `shasum`.

```bash
shasum -a 256 -c SHA256SUMS
bash verify-data.sh
```

The verifier checks pair ordering, worker counts and layouts, compares the original pair records and executable hashes, verifies the span summaries against individual profiles, and recomputes the benchmark and ROM statistics. It does not require Rust or a LeanVM checkout.

## Check the review patch

Run `bash check-release.sh` with Git, rustup and the normal LeanVM native build tools. The script fetches [the pinned baseline](https://github.com/leanEthereum/leanVM/commit/06e5c9cd6981103786f9d0a17324241b559a50d3) into a scratch directory and applies [the review patch](patches/review.patch). It uses Rust 1.98.1 (`48a229cea`), rustfmt and Clippy, and leaves the scratch checkout available for inspection. It requires access to crates.io or an already populated Cargo cache.

All source-dependent scripts accept `LEANVM_BASELINE_SOURCE` as a Git URL or absolute path to an existing local repository containing the pinned commit. Use `LEANVM_RUST_TOOLCHAIN=stable` if your locally installed stable alias resolves to exactly the expected Rust 1.98.1 compiler. The scripts check the compiler version before building.

## Rerun timings

On Apple ARM64 macOS, run `bash benchmark/reproduce.sh`. The driver uses the checked-in leanDA ELF, a deterministic one-blob workload, Jemalloc and plain proofs at log inverse rate 1. Allow several GiB of RAM and disk for the native builds. Use a quiet, AC-powered machine. The expected setup has four performance workers plus two efficiency workers. A different topology changes timings, and the profile driver checks that six workers were observed.

The timed revision and the review patch are both bundled. The benchmark script uses the timed revision's patch and two isolated Cargo target directories. It times 30 alternating pairs and verifies every proof outside the timed interval. It then compiles and runs separate instrumented binaries. Rebuilt binary hashes can differ due to compilation paths. The published hashes identify the actual binaries used. See the [benchmark report](benchmark/report.md) for the six-pair historical baseline, the timing boundary, interval method and profiling limitations.

## Reproduce ROM inputs and sensitivity checks

```bash
bash rom/phase1/reproduce.sh
bash rom/phase2/reproduce.sh
bash rom/reproduce.sh
```

Phase 1 reruns interpreter-only access counting and writes four CSVs to its printed scratch directory. The original CSVs are in [rom/phase2/inputs](rom/phase2/inputs/). Phase 2 regenerates metadata from the pinned source and checks both cost outputs. Phase 3 checks the guest's decoded EXT selector, regenerates circuit shapes and checks the routing cost model. These steps do not benchmark a ROM prover.
