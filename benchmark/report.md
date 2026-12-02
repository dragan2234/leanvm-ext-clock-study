# LeanVM #414 · EXT clock performance investigation

## Decision

**GO for retaining the standalone 32-word EXT clock on the tested leanDA configuration.** The original +10.42% increase did not reproduce with the same binaries. In 30 alternating pairs the optimized prover was faster in 25, with a median paired difference of −4.64% and a 95% two-pair block bootstrap interval of [−5.70%, −3.28%]. The profiles found a repeatable address reconstruction cost of about 0.28 ms per proof. Flock reductions and PCS openings were the two largest measured savings. The cause of the difference between sessions remains unresolved. Existing results support retaining the change without another optimization. A second machine or independently scheduled session is needed before generalizing the performance claim.

The work covers only the ordered memory bus on `riscv-exploration`. Baseline `06e5c9cd6981103786f9d0a17324241b559a50d3` is the optimized commit's parent. The optimized revision is `02714391baafa3619f581c6d374fcd15ce7840ea`. The exact diff is bundled. [Baseline source](https://github.com/leanEthereum/leanVM/tree/06e5c9cd6981103786f9d0a17324241b559a50d3) · [Optimization diff](../patches/measured.patch)

## Original six pairs

`Δ = 100 × (optimized / baseline − 1)`. Negative values favor the optimized prover.

| Pair | First | Baseline (s) | Optimized (s) | Δ |
|---:|---|---:|---:|---:|
| 1 | Baseline | 0.888551 | 0.894556 | +0.68% |
| 2 | Optimized | 0.904477 | 0.889743 | −1.63% |
| 3 | Baseline | 0.875934 | 1.040219 | +18.76% |
| 4 | Optimized | 0.945348 | 1.052314 | +11.31% |
| 5 | Baseline | 0.885993 | 0.963898 | +8.79% |
| 6 | Optimized | 0.943145 | 1.016002 | +7.72% |

The original +10.42% is the ratio of the two unpaired medians, 0.989950 s and 0.896514 s. The paired median was +8.26%. The first two differences were small and had opposite signs. The last four were positive in both orders. The order-specific medians were +8.79% baseline-first and +7.72% optimized-first. With only three observations per order and no original stage or thermal telemetry, the first-side assignment alone does not explain the pattern. The block interval uses only three blocks and has limited inferential value. [Original run data](original-six.csv)

## Matched rerun

Apple M1 Pro, eight CPU cores (six performance and two efficiency), 16 GB RAM, macOS 26.2 (25C56), Rust 1.98.1. Both Phase 3 executables were reused and their SHA-256 hashes matched the saved originals. The release build used default target CPU settings because it was invoked from outside the source tree using `--manifest-path`. The recorded Cargo fingerprints had empty Rust flags. The Apple aarch64 default still exposes AES and NEON. These measurements apply to that build configuration.

Each process used the same deterministic one-blob leanDA workload, Jemalloc, and a plain proof with `log_inv_rate=1`. `LEANVM_NUM_THREADS=4` requested four performance workers. The pool reported six workers including two efficiency workers in every run. Each process executed a sizing pass before timing `Prover::prove`, which includes execution and witness generation. Verification was outside the timed interval. Every proof decoded and verified against the corresponding implementation and the expected host output. There were no failed runs. Two warm-up pairs were discarded. There were 15 baseline-first and 15 optimized-first pairs, with a 1.5 s wait before each invocation. All measurements used fresh processes, across one local session with no concurrent benchmark builds or profiling.

AC power and disabled low-power mode were observed at the start and at five checkpoints. One-minute load ranged from 2.08 to 5.87. The machine did not expose thermal or performance warning status through `pmset` (`0xe00002bc`). The design reduces warm-up and short-term order confounding. Temperature, frequency, CPU placement and other system activity could still vary. [Run data](ab/runs.csv) · [Configuration and binary hashes](ab/metadata.json) · [Power and thermal query results](ab/environment.jsonl)

| Metric | Original | Rerun |
|---|---:|---:|
| Retained pairs | 6 | 30 |
| Baseline median | 896.514 ms | 904.200 ms |
| Optimized median | 989.950 ms | 863.503 ms |
| Ratio of marginal medians | +10.42% | −4.50% |
| Paired median | +8.26% | −4.64% |
| 95% block interval, paired median | [−0.48%, +15.04%] | [−5.70%, −3.28%] |
| Paired mean | +7.61% | −4.32% |
| 95% block interval, paired mean | [−0.48%, +15.04%] | [−7.15%, −0.82%] |
| Sample variance of Δ (percentage points squared) | 54.56 | 101.88 |
| Sample SD of Δ (percentage points) | 7.39 | 10.09 |
| Optimized faster | 1/6 | 25/30 |
| Median Δ when baseline ran first | +8.79% | −3.87% |
| Median Δ when optimized ran first | +7.72% | −4.98% |

The percentile bootstrap draws 20,000 resamples of consecutive, nonoverlapping two-pair blocks. Each block contains both execution orders and preserves some short-range dependence. An ordinary pair bootstrap gives a rerun median interval of [−5.70%, −2.93%] and mean interval of [−7.41%, −0.40%]. Every six-pair block in the rerun had a negative median. Pair 5 was +41.05% and remains in every calculation. The intervals model repeatability within the observed session, with dependence beyond each block and between-session variation left unmodeled. [All paired differences](analysis/paired.csv) · [Full statistics](analysis/statistics.json)

| Observed size / resource metric | Baseline | Optimized |
|---|---:|---:|
| EXT clock positions before padding | 2,495 | 1,952 |
| EXT clock stride in 64-bit words | 64 | 32 |
| EXT rows / guest cycles | 32,768 / 643,615 | 32,768 / 643,615 |
| Placed committed words | 29,058,880 | 28,075,840 |
| PCS lane-rounded words | 29,360,128 | 28,311,552 |
| Median peak RSS | 3,821,854,720 B | 3,675,250,688 B |
| Serialized proof size | 348,242 B | 344,282 B |

The same layout metrics were reproduced in both timed and profiled runs. Placed words decreased 3.38%, lane-rounded words 3.57%, and median peak RSS 3.84%. RSS is the process high-water mark after proving and includes setup.

## Separate profiling runs

Two separate profiling builds used a tracing subscriber and added instrumentation around EXT clock witness creation and the push/pull bus leaf tuple blocks. Production algorithms are identical to their respective commits. There was one warm-up pair and eight retained alternating pairs. The profile binaries had distinct hashes, matched the expected per-arm circuit shapes and produced verified proofs. A stale candidate artifact detected before profiling was discarded and the two arms now use isolated Cargo target directories. The regressions and savings below are inclusive wall-time medians. Indented stages overlap their parents. Paired deltas are computed per pair before taking the median.

| Stage | Baseline (ms) | Optimized (ms) | Paired Δ (ms) | Slower pairs |
|---|---:|---:|---:|---:|
| Total prove | 879.533 | 839.473 | −39.560 | 0/8 |
| Guest execution | 34.305 | 34.310 | +0.086 | 5/8 |
| Witness generation | 46.302 | 45.237 | −0.704 | 3/8 |
| ↳ EXT clock circuit witness | 3.019 | 1.867 | −1.152 | 0/8 |
| Polynomial commitment | 154.401 | 152.873 | −1.702 | 1/8 |
| Flock reductions | 335.146 | 320.716 | −15.158 | 0/8 |
| ↳ Zerocheck | 302.894 | 288.839 | −14.372 | 0/8 |
| ↳ Lincheck | 31.021 | 30.499 | −0.518 | 3/8 |
| Memory bus | 53.864 | 53.897 | −0.028 | 4/8 |
| ↳ Bus leaves | 14.897 | 14.845 | +0.015 | 4/8 |
| ↳ EXT ordinary offset tuple leaves | 0.373 | 0.566 | +0.140 | 7/8 |
| ↳ EXT conditional high-`b` offset tuple leaves | 0.215 | 0.352 | +0.138 | 7/8 |
| ↳ Combined EXT offset tuple leaves | 0.600 | 0.916 | +0.279 | 7/8 |
| ↳ Bus GKR | 35.210 | 35.300 | +0.081 | 5/8 |
| Table constraints and sumcheck | 10.517 | 10.242 | −0.175 | 2/8 |
| PCS opening | 230.505 | 220.371 | −10.559 | 0/8 |
| ↳ PCS opening sumcheck spans | 110.231 | 104.429 | −5.926 | 0/8 |

`Build EXT clock` covers the EXT circuit's witness filling, including carry masks. Flock checks the clock circuits together with other circuits under shared challenges, so an independent EXT time for the entire reduction cannot be read from these spans. The EXT offset leaf span includes timing for field arithmetic, column loads and the parallel fill. It does not measure the cost of individual machine instructions. The commitment's `NTT` span includes hashing batches as encoding finishes, while its separate `Merkle` span measures builder finalization. [Stage timings](analysis/stage-medians.csv) · [All traced spans](profile/spans.csv) · [PCS commitment source](https://github.com/leanEthereum/leanVM/blob/06e5c9cd6981103786f9d0a17324241b559a50d3/crates/pcs/src/whir/commit.rs#L95-L124)

The profiled process used medians of 3.820 s versus 3.686 s of user CPU, 0.856 s versus 0.820 s of system CPU and 21,192 versus 20,344 involuntary context switches. The counters cover setup, proving and verification. They give no evidence of increased process-wide scheduling activity in the optimized arm. They cannot assign scheduling cost to a prover stage. Cache misses, stalls, bandwidth and core residency were not measured. [Process resource measurements](profile/resources.csv)

## Source explanation and optional follow-up

1. **Clock witness and reductions.** `Ext::clock_circuit` places each carry product in its port rather than reserving extra tail positions. `Ext::clock_witness` fills the packed mask and its checked products. `Witness::build` constructs the circuit witness tables. `Program::prove_reductions` passes the circuit instances to Flock, which runs the batched zerocheck then lincheck. The measured timings are consistent with the smaller circuit and packed witness reducing work at these stages. They do not allocate the full Flock savings to a specific subkernel. EXT circuit and packed witness (`crates/leanvm_core/src/rv/semantics/ext.rs:91`) · Witness construction (`crates/leanvm_core/src/cpu/witness.rs:112`) · Flock caller (`crates/leanvm_core/src/cpu/program.rs:272`) · [Flock reducer](https://github.com/leanEthereum/leanVM/blob/06e5c9cd6981103786f9d0a17324241b559a50d3/crates/flock/src/reduction.rs#L198-L228)
2. **Bus reconstruction.** `ClassTable` now expresses four ordinary limb addresses as `p + m` and the two gated high-`b` addresses as `p + m + bp + bm`, where `p` is the pointer, `m` the carry mask and `b` the base-field selector. Addition is XOR. The old offset address was a single column. The two affected high-`b) addresses now use two additional base-field products each. The leaf compiler flattens the sums before weighting them, so there are `2 × (4 × 1 + 2 × 3) × 32,768 = 655,360` extra base-by-extension weighted address terms and `2 × 2 × 2 × 32,768 = 262,144` extra base-field address products across both bus directions. The selector pull also adds one weighted term per EXT row, and the table constraints add two Boolean identities. These are counts of evaluated terms, with compiler instruction counts and cache behavior unmeasured. More arithmetic is demonstrable. Column streams change as well, and the measured 0.279 ms includes both effects. Address tuples (`crates/leanvm_core/src/tables/table.rs:282`) · Boolean identities (`crates/leanvm_core/src/tables/table.rs:351`) · Leaf term construction (`crates/leanvm_core/src/bus/leaves.rs:39`) · Apple aarch64 leaf kernel (`crates/leanvm_core/src/bus/leaves.rs:171`)
3. **Possible leaf-only improvement.** If the address cost becomes material in another workload, group each address expression in the base field before applying its fingerprint weight. Compute `w(p + m)` or `w((1 + b)(p + m))`, using distributivity for every field value of `b`. This preserves the bus polynomial, the two Boolean constraints and the 32-word stride. The theoretical saving is the 655,360 extra weighted address terms and 131,072 of the extra base-field products. The implementation would touch leaf term construction and backend evaluators, and should test that the emitted fingerprint agrees on arbitrary column values. There would still be separate pointer and mask loads. The observed offset penalty is roughly 0.03% of total profiling time, so recovering that scale of time would have little benefit for this workload. No timing estimate beyond the measured scale is justified. No further optimization was implemented.

**Diagnosis.** The extra bus arithmetic is real and locally repeatable. Total bus time was effectively flat, and the net performance benefit appears in both the uninstrumented comparison and the end-to-end profiles. The original +10.42% is a session-dependent result with an unidentified cause. The available data do not distinguish background contention, thermal or frequency changes, scheduling, or other sources of run-to-run variation in that original session.

## Proof compatibility

The optimization changes the committed circuit layout, address expressions and constraint list. It therefore requires a proof protocol version bump even though the guest ELF, public program digest and instruction semantics stay the same. This branch versions the wire envelopes through `ProofKind::envelope` and `TreeProof::ENVELOPE`. The optimized commit already changes plain `LVMP` 17→18, ZK `LVMZ` 1→2 and tree `LVMT` 19→20, and updates their transcript domains. The Phase 3 plain proof specimens carry those header versions, and the Phase 3 harness required reciprocal `UnsupportedVersion` errors. Phase 4 reverified each same-revision plain proof. The ZK and tree version review is by source inspection. No additional version change is needed for this investigation. Plain and ZK envelopes (`crates/leanvm_core/src/cpu/proof.rs:28`) · Tree envelope (`crates/leanvm_core/src/rec/tree/proof.rs:28`) · Plain and ZK domains (`crates/leanvm_core/src/cpu/program.rs:49`) · Tree domain (`crates/leanvm_core/src/rec/tree/design.rs:39`)

## Reproduction

Run the commands in the `benchmark/` directory. See the [package README](../README.md) for the review patch and release checks.

From the extracted bundle, recompute the statistics with Python 3:

```bash
python3 analyze.py original-six.csv ab/runs.csv verification-output
python3 summarize-profile.py profile verification-output
diff -ru analysis verification-output
(cd .. && shasum -a 256 -c SHA256SUMS)
```

Run `bash reproduce.sh` on macOS to rebuild and time them. It fetches the pinned baseline and applies the exact optimized diff in fresh scratch trees, uses Rust 1.98.1 and assumes the machine can supply four performance and two efficiency workers under this prover's topology rules. It then collects uninstrumented timings before building and running the separate profiler. On the measurement machine, the scripts and data were verified against the pinned local trees. The patched source and archived results can be checked independently. See the package README for the checks rerun during publication preparation. Rebuilt executable hashes may differ with toolchains, build paths or dependencies. The recorded SHA-256 values identify the binaries actually used.

For optimized source locations without the original scratch tree, apply the bundled patch and read the cited paths under the resulting checkout. Raw per-process profiles and summarized stage timings are included. No production source checkout, remote branch, issue or CI workflow was changed during Phase 4.
