# `main` against `main-again`

- Base `main` (`commit:e9dec2352f6f22a981335aa6863a8d0e08847fb4`): seqframe 0.3.0, commit `e9dec2352f6f22a981335aa6863a8d0e08847fb4`, wheel `af4620e617fb76ff`, rustc 1.99.1 (58cf8f9c3 2026-10-13); run `f02c629e03da000e`
  - ordering v1 (`65fee4d3bcc9a157`): 4 blocks of 3 trials after 1 warm-ups
  - Intel(R) Core(TM) i7-8700K CPU @ 3.70GHz, 4 usable CPUs, Debian GNU/Linux 13 (trixie)
- Candidate `main-again` (`commit:e9dec2352f6f22a981335aa6863a8d0e08847fb4`): seqframe 0.3.0, commit `e9dec2352f6f22a981335aa6863a8d0e08847fb4`, wheel `af4620e617fb76ff`, rustc 1.99.1 (58cf8f9c3 2026-10-13); run `f02c629e03da000e`
  - ordering v1 (`65fee4d3bcc9a157`): 4 blocks of 3 trials after 1 warm-ups
  - Intel(R) Core(TM) i7-8700K CPU @ 3.70GHz, 4 usable CPUs, Debian GNU/Linux 13 (trixie)
- Same build: yes, so every ratio below is noise
- Interleaved: yes
- Data `clocks-1m`: file `b6e26502a1a6d555`

Wall times show the median and 25th to 75th percentiles across trials.
Ratios are medians of within-block ratios of medians (candidate/base). The range covers wall ratios.
Other CPU shows the maximum cores used by other processes per side. Treat busy runs with caution.
Only validated answers to the same question get ratios. No threshold is applied.

## Equivalent contracts

Ratios require the same contract and pinned engine layout.

- Base layout: target_partitions 4, batch_size 8192
- Candidate layout: target_partitions 4, batch_size 8192

| Workload | Status | Base wall | Candidate wall | Other CPU (base / candidate) | Wall ratio | Block range | CPU ratio | First output ratio | Peak RSS ratio |
|---|---|---|---|---|---|---|---|---|---|
| files_disjoint_lag | comparable | 74.98 ms (73.07 ms to 79.23 ms) | 78.29 ms (73.52 ms to 79.01 ms) | 0.077 / 0.056 | 1.014 | 0.987 to 1.064 | 1.024 | 0.987 | 1.074 |
| files_disjoint_sort | comparable | 77.44 ms (72.78 ms to 79.49 ms) | 73.30 ms (68.06 ms to 77.37 ms) | 0.412 / 0.133 | 0.945 | 0.850 to 1.051 | 0.956 | 0.879 | 1.038 |
| files_overlapping_sort | comparable | 81.17 ms (77.52 ms to 85.57 ms) | 80.63 ms (77.21 ms to 91.40 ms) | 0.448 / 2.690 | 0.974 | 0.953 to 1.356 | 0.996 | 0.961 | 1.040 |
