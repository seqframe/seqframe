# `main` against `main-again`

- Base `main` (`commit:e9dec2352f6f22a981335aa6863a8d0e08847fb4`): seqframe 0.3.0, commit `e9dec2352f6f22a981335aa6863a8d0e08847fb4`, wheel `af4620e617fb76ff`, rustc 1.99.1 (58cf8f9c3 2026-10-13); run `3e354a81dc22ffd7`
  - ordering v1 (`65fee4d3bcc9a157`): 3 blocks of 2 trials after 1 warm-ups
  - Intel(R) Core(TM) i7-8700K CPU @ 3.70GHz, 4 usable CPUs, Debian GNU/Linux 13 (trixie)
- Candidate `main-again` (`commit:e9dec2352f6f22a981335aa6863a8d0e08847fb4`): seqframe 0.3.0, commit `e9dec2352f6f22a981335aa6863a8d0e08847fb4`, wheel `af4620e617fb76ff`, rustc 1.99.1 (58cf8f9c3 2026-10-13); run `3e354a81dc22ffd7`
  - ordering v1 (`65fee4d3bcc9a157`): 3 blocks of 2 trials after 1 warm-ups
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

- Base layout: target_partitions 2, batch_size 1
- Candidate layout: target_partitions 2, batch_size 1

| Workload | Status | Base wall | Candidate wall | Other CPU (base / candidate) | Wall ratio | Block range | CPU ratio | First output ratio | Peak RSS ratio |
|---|---|---|---|---|---|---|---|---|---|
| fragments_5k | comparable | 39.28 ms (37.63 ms to 40.34 ms) | 40.78 ms (39.61 ms to 41.49 ms) | 0.065 / 0.058 | 1.030 | 0.979 to 1.096 | 0.993 | 1.090 | 1.041 |
| fragments_10k | comparable | 81.04 ms (79.50 ms to 84.36 ms) | 79.46 ms (78.12 ms to 84.03 ms) | 0.046 / 0.088 | 1.037 | 0.917 to 1.049 | 1.002 | 0.974 | 1.069 |
| fragments_20k | comparable | 158.48 ms (154.68 ms to 162.29 ms) | 170.06 ms (165.93 ms to 177.23 ms) | 0.158 / 0.067 | 1.059 | 1.028 to 40.443 | 1.049 | 1.099 | 1.020 |
| fragments_40k | comparable | 48.986 s (48.133 s to 52.566 s) | 47.572 s (47.407 s to 48.477 s) | 0.075 / 0.070 | 0.996 | 0.882 to 1.061 | 1.001 | 1.004 | 1.000 |
| chunks_10k | comparable | 89.36 ms (86.09 ms to 92.61 ms) | 85.56 ms (84.99 ms to 89.17 ms) | 0.062 / 0.101 | 0.967 | 0.960 to 0.989 | 0.975 | 0.953 | 0.990 |
| fragments_stable_20k | comparable | 121.35 ms (117.88 ms to 123.67 ms) | 122.53 ms (121.46 ms to 125.23 ms) | 0.073 / 0.053 | 1.031 | 0.961 to 1.061 | 1.007 | 1.018 | 0.993 |
| fragments_window_20k | comparable | 100.70 ms (99.25 ms to 105.43 ms) | 98.78 ms (97.77 ms to 99.16 ms) | 0.127 / 0.063 | 0.954 | 0.947 to 0.992 | 0.954 | 0.995 | 1.015 |
| fragments_stable_40k | comparable | 246.62 ms (243.21 ms to 249.51 ms) | 251.81 ms (249.24 ms to 254.49 ms) | 0.097 / 0.032 | 1.014 | 1.006 to 1.034 | 1.018 | 1.034 | 1.034 |
| fragments_window_40k | comparable | 198.87 ms (198.01 ms to 200.02 ms) | 199.44 ms (196.44 ms to 201.43 ms) | 0.114 / 0.062 | 0.996 | 0.981 to 1.002 | 0.996 | 1.005 | 1.018 |
