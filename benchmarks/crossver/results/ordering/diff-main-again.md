# `main` against `main-again`

- Base `main` (`commit:e9dec2352f6f22a981335aa6863a8d0e08847fb4`): seqframe 0.3.0, commit `e9dec2352f6f22a981335aa6863a8d0e08847fb4`, wheel `af4620e617fb76ff`, rustc 1.99.1 (58cf8f9c3 2026-10-13); run `0caa1a3914531c62`
  - ordering v2 (`16a53fb236a407a8`): 2 blocks of 1 trials after 1 warm-ups
  - Intel(R) Core(TM) i7-8700K CPU @ 3.70GHz, 4 usable CPUs, Debian GNU/Linux 13 (trixie)
- Candidate `main-again` (`commit:e9dec2352f6f22a981335aa6863a8d0e08847fb4`): seqframe 0.3.0, commit `e9dec2352f6f22a981335aa6863a8d0e08847fb4`, wheel `af4620e617fb76ff`, rustc 1.99.1 (58cf8f9c3 2026-10-13); run `0caa1a3914531c62`
  - ordering v2 (`16a53fb236a407a8`): 2 blocks of 1 trials after 1 warm-ups
  - Intel(R) Core(TM) i7-8700K CPU @ 3.70GHz, 4 usable CPUs, Debian GNU/Linux 13 (trixie)
- Same build: yes, so every ratio below is noise
- Interleaved: yes
- Data `taxi-2023-ordered`: file `3a6baba762a1d20e`, nyc_tlc_yellow_2023 v0.2.0, large/ordered; catalog commit `25fb468bf3ab`, manifest `6bf9ddecb8e78605`, which states the sources `32df6f67578fa86c`
- Data `clocks-1m`: file `b6e26502a1a6d555`

Wall times show the median and 25th to 75th percentiles across trials.
Ratios are medians of within-block ratios of medians (candidate/base). The range covers wall ratios.
Other CPU shows the maximum cores used by other processes per side. Treat busy runs with caution.
Only validated answers to the same question get ratios. No threshold is applied.

## Equivalent contracts

Ratios require the same contract and pinned engine layout.

- Base layout: target_partitions 8, batch_size 256
- Candidate layout: target_partitions 8, batch_size 256

| Workload | Status | Base wall | Candidate wall | Other CPU (base / candidate) | Wall ratio | Block range | CPU ratio | First output ratio | Peak RSS ratio |
|---|---|---|---|---|---|---|---|---|---|
| trace_zone_size_memory | comparable | 2.374 s (2.364 s to 2.384 s) | 2.380 s (2.358 s to 2.403 s) | 0.083 / 0.092 | 1.003 | 0.976 to 1.030 | 1.003 | 1.001 | 1.025 |
| ties_filter_stream | wrong result | wrong result | wrong result | 0.000 / 0.000 | suppressed |  |  |  |  |
| opposite_order | comparable | 5.622 s (5.611 s to 5.634 s) | 4.135 s (3.410 s to 4.860 s) | 0.041 / 0.028 | 0.737 | 0.476 to 0.998 | 0.819 | 0.969 | 1.021 |
| files_overlapping_sort | comparable | 206.77 ms (204.37 ms to 209.17 ms) | 206.79 ms (203.40 ms to 210.17 ms) | 0.000 / 0.056 | 1.000 | 0.990 to 1.009 | 0.986 | 1.049 | 1.006 |

- `ties_filter_stream`: base: column total_amount, row 727483: 56.65, expected -56.65
- `ties_filter_stream`: candidate: column total_amount, row 727483: 56.65, expected -56.65
