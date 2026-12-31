# `main` against `main-again`

- Base `main` (`commit:e9dec2352f6f22a981335aa6863a8d0e08847fb4`): seqframe 0.3.0, commit `e9dec2352f6f22a981335aa6863a8d0e08847fb4`, wheel `af4620e617fb76ff`, rustc 1.99.1 (58cf8f9c3 2026-10-13); run `168ddefcf2ded74b`
  - ordering v2 (`d8a3d09291ac2daf`): 2 blocks of 1 trials after 1 warm-ups
  - Intel(R) Core(TM) i7-8700K CPU @ 3.70GHz, 4 usable CPUs, Debian GNU/Linux 13 (trixie)
- Candidate `main-again` (`commit:e9dec2352f6f22a981335aa6863a8d0e08847fb4`): seqframe 0.3.0, commit `e9dec2352f6f22a981335aa6863a8d0e08847fb4`, wheel `af4620e617fb76ff`, rustc 1.99.1 (58cf8f9c3 2026-10-13); run `168ddefcf2ded74b`
  - ordering v2 (`d8a3d09291ac2daf`): 2 blocks of 1 trials after 1 warm-ups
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
| trace_zone_size_memory | comparable | 2.389 s (2.389 s to 2.390 s) | 2.392 s (2.353 s to 2.430 s) | 0.089 / 0.097 | 1.001 | 0.969 to 1.033 | 1.007 | 1.002 | 1.016 |
| ties_filter_stream | wrong result | wrong result | wrong result | 0.029 / 0.103 | suppressed |  |  |  |  |
| opposite_order | comparable | 5.686 s (5.638 s to 5.735 s) | 5.140 s (4.808 s to 5.472 s) | 0.089 / 0.079 | 0.902 | 0.801 to 1.004 | 0.920 | 1.048 | 1.140 |
| files_overlapping_sort | comparable | 228.30 ms (214.75 ms to 241.86 ms) | 206.80 ms (204.45 ms to 209.16 ms) | 1.238 / 0.165 | 0.921 | 0.791 to 1.051 | 1.031 | 0.729 | 0.989 |

- `ties_filter_stream`: base: column total_amount, row 727483: 56.65, expected -56.65
- `ties_filter_stream`: candidate: column total_amount, row 727483: 56.65, expected -56.65
