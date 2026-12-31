# `main` against `main-again`

- Base `main` (`commit:e9dec2352f6f22a981335aa6863a8d0e08847fb4`): seqframe 0.3.0, commit `e9dec2352f6f22a981335aa6863a8d0e08847fb4`, wheel `af4620e617fb76ff`, rustc 1.99.1 (58cf8f9c3 2026-10-13); run `7c6ece373cc3b83f`
  - ordering v1 (`65fee4d3bcc9a157`): 4 blocks of 3 trials after 1 warm-ups
  - Intel(R) Core(TM) i7-8700K CPU @ 3.70GHz, 4 usable CPUs, Debian GNU/Linux 13 (trixie)
- Candidate `main-again` (`commit:e9dec2352f6f22a981335aa6863a8d0e08847fb4`): seqframe 0.3.0, commit `e9dec2352f6f22a981335aa6863a8d0e08847fb4`, wheel `af4620e617fb76ff`, rustc 1.99.1 (58cf8f9c3 2026-10-13); run `7c6ece373cc3b83f`
  - ordering v1 (`65fee4d3bcc9a157`): 4 blocks of 3 trials after 1 warm-ups
  - Intel(R) Core(TM) i7-8700K CPU @ 3.70GHz, 4 usable CPUs, Debian GNU/Linux 13 (trixie)
- Same build: yes, so every ratio below is noise
- Interleaved: yes
- Data `github-small-original`: file `77c4cb99a3bafa03`, gh_archive_2024_01 v0.2.0, small/original; catalog commit `25fb468bf3ab`, manifest `e645c7bf4fbd5c87`, which states the sources `0212afd8187544d4`, `2e7a8d9317e0e096`, `c95058ad215b7fb7`, `5fb7b0cacd66b977`

Wall times show the median and 25th to 75th percentiles across trials.
Ratios are medians of within-block ratios of medians (candidate/base). The range covers wall ratios.
Other CPU shows the maximum cores used by other processes per side. Treat busy runs with caution.
Only validated answers to the same question get ratios. No threshold is applied.

## Equivalent contracts

Ratios require the same contract and pinned engine layout.

- Base layout: target_partitions 1, batch_size 8192
- Candidate layout: target_partitions 1, batch_size 8192

| Workload | Status | Base wall | Candidate wall | Other CPU (base / candidate) | Wall ratio | Block range | CPU ratio | First output ratio | Peak RSS ratio |
|---|---|---|---|---|---|---|---|---|---|
| fragments_5k | comparable | 1.28 ms (1.27 ms to 1.30 ms) | 1.30 ms (1.28 ms to 1.32 ms) | 0.493 / 0.413 | 1.016 | 0.992 to 1.045 | 1.016 | 1.015 | 0.981 |
| fragments_10k | comparable | 1.73 ms (1.70 ms to 1.74 ms) | 1.69 ms (1.68 ms to 1.78 ms) | 0.368 / 0.000 | 0.993 | 0.969 to 1.032 | 0.995 | 0.993 | 0.973 |
| fragments_20k | comparable | 2.91 ms (2.88 ms to 2.94 ms) | 2.91 ms (2.88 ms to 2.96 ms) | 0.074 / 1.111 | 1.002 | 0.991 to 1.025 | 1.012 | 1.002 | 0.984 |
| fragments_40k | comparable | 4.85 ms (4.79 ms to 4.88 ms) | 4.82 ms (4.72 ms to 4.89 ms) | 0.555 / 0.597 | 0.997 | 0.990 to 1.012 | 1.020 | 0.993 | 1.028 |
| fragments_100k | comparable | 9.64 ms (9.52 ms to 9.87 ms) | 9.65 ms (9.49 ms to 9.80 ms) | 0.311 / 0.317 | 1.004 | 0.974 to 1.025 | 0.977 | 1.028 | 0.964 |
| chunks_10k | comparable | 19.62 ms (19.25 ms to 19.88 ms) | 19.11 ms (18.94 ms to 19.37 ms) | 0.174 / 0.202 | 0.981 | 0.954 to 1.003 | 0.982 | 0.981 | 0.993 |
| chunks_100k | comparable | 1.385 s (1.357 s to 1.399 s) | 1.374 s (1.354 s to 1.391 s) | 0.052 / 0.044 | 0.993 | 0.979 to 1.007 | 0.991 | 0.992 | 1.003 |
| fragments_stable_20k | comparable | 0.75 ms (0.73 ms to 0.76 ms) | 0.76 ms (0.73 ms to 0.80 ms) | 0.077 / 0.540 | 1.026 | 0.950 to 1.097 | 1.025 | 1.026 | 0.964 |
| fragments_window_20k | comparable | 1.73 ms (1.71 ms to 1.76 ms) | 1.68 ms (1.65 ms to 1.70 ms) | 1.828 / 0.315 | 0.967 | 0.626 to 0.974 | 0.967 | 0.969 | 1.009 |
| fragments_stable_40k | comparable | 2.19 ms (2.15 ms to 2.23 ms) | 2.15 ms (2.11 ms to 2.17 ms) | 0.242 / 0.000 | 0.969 | 0.942 to 1.031 | 0.993 | 0.962 | 1.018 |
| fragments_window_40k | comparable | 2.65 ms (2.53 ms to 2.80 ms) | 2.59 ms (2.57 ms to 2.61 ms) | 0.637 / 0.620 | 0.986 | 0.853 to 1.033 | 0.986 | 0.984 | 1.000 |
