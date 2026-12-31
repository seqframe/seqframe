# `main` against `main-again`

- Base `main` (`commit:e9dec2352f6f22a981335aa6863a8d0e08847fb4`): seqframe 0.3.0, commit `e9dec2352f6f22a981335aa6863a8d0e08847fb4`, wheel `af4620e617fb76ff`, rustc 1.99.1 (58cf8f9c3 2026-10-13); run `af99d57005d86f3a`
  - ordering v2 (`4b136136cbdada25`): 2 blocks of 1 trials after 1 warm-ups
  - Intel(R) Core(TM) i7-8700K CPU @ 3.70GHz, 4 usable CPUs, Debian GNU/Linux 13 (trixie)
- Candidate `main-again` (`commit:e9dec2352f6f22a981335aa6863a8d0e08847fb4`): seqframe 0.3.0, commit `e9dec2352f6f22a981335aa6863a8d0e08847fb4`, wheel `af4620e617fb76ff`, rustc 1.99.1 (58cf8f9c3 2026-10-13); run `af99d57005d86f3a`
  - ordering v2 (`4b136136cbdada25`): 2 blocks of 1 trials after 1 warm-ups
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
| trace_zone_size_memory | comparable | 2.390 s (2.383 s to 2.396 s) | 2.420 s (2.410 s to 2.430 s) | 0.066 / 0.179 | 1.013 | 0.999 to 1.026 | 1.009 | 1.013 | 1.026 |
| ties_filter_stream | wrong result | wrong result | wrong result | 0.159 / 0.021 | suppressed |  |  |  |  |
| opposite_order | comparable | 4.628 s (3.773 s to 5.482 s) | 6.294 s (6.089 s to 6.499 s) | 0.890 / 0.786 | 1.613 | 0.929 to 2.297 | 1.364 | 1.062 | 0.890 |
| files_overlapping_sort | comparable | 226.30 ms (216.79 ms to 235.82 ms) | 209.70 ms (207.58 ms to 211.81 ms) | 0.276 / 0.136 | 0.935 | 0.837 to 1.032 | 0.970 | 1.065 | 0.698 |

- `ties_filter_stream`: base: column total_amount, row 727483: 56.65, expected -56.65
- `ties_filter_stream`: candidate: column total_amount, row 727483: 56.65, expected -56.65
