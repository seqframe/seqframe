# `main` against `main-again`

- Base `main` (`commit:e9dec2352f6f22a981335aa6863a8d0e08847fb4`): seqframe 0.3.0, commit `e9dec2352f6f22a981335aa6863a8d0e08847fb4`, wheel `af4620e617fb76ff`, rustc 1.99.1 (58cf8f9c3 2026-10-13); run `bf03bdf852660d23`
  - ordering v1 (`65fee4d3bcc9a157`): 3 blocks of 2 trials after 1 warm-ups
  - Intel(R) Core(TM) i7-8700K CPU @ 3.70GHz, 4 usable CPUs, Debian GNU/Linux 13 (trixie)
- Candidate `main-again` (`commit:e9dec2352f6f22a981335aa6863a8d0e08847fb4`): seqframe 0.3.0, commit `e9dec2352f6f22a981335aa6863a8d0e08847fb4`, wheel `af4620e617fb76ff`, rustc 1.99.1 (58cf8f9c3 2026-10-13); run `bf03bdf852660d23`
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

- Base layout: target_partitions 8, batch_size 1
- Candidate layout: target_partitions 8, batch_size 1

| Workload | Status | Base wall | Candidate wall | Other CPU (base / candidate) | Wall ratio | Block range | CPU ratio | First output ratio | Peak RSS ratio |
|---|---|---|---|---|---|---|---|---|---|
| fragments_5k | comparable | 42.92 ms (40.31 ms to 44.22 ms) | 42.31 ms (40.28 ms to 44.44 ms) | 0.048 / 1.913 | 0.988 | 0.908 to 1.105 | 1.034 | 0.926 | 0.978 |
| fragments_10k | comparable | 85.61 ms (84.47 ms to 86.04 ms) | 86.78 ms (85.93 ms to 88.36 ms) | 0.017 / 0.077 | 1.020 | 1.016 to 1.042 | 1.021 | 1.071 | 0.986 |
| fragments_20k | comparable | 170.24 ms (165.60 ms to 172.53 ms) | 160.59 ms (157.69 ms to 163.04 ms) | 0.061 / 0.021 | 0.965 | 0.914 to 0.974 | 0.981 | 0.877 | 0.972 |
| fragments_40k | comparable | 7.694 s (7.658 s to 7.711 s) | 7.710 s (7.690 s to 7.741 s) | 0.117 / 0.103 | 1.002 | 1.001 to 1.030 | 1.008 | 1.002 | 1.026 |
| chunks_10k | comparable | 91.60 ms (89.37 ms to 93.41 ms) | 90.60 ms (88.78 ms to 92.96 ms) | 0.066 / 0.106 | 1.001 | 0.963 to 1.003 | 0.990 | 0.997 | 0.974 |
| fragments_stable_20k | comparable | 112.86 ms (109.26 ms to 116.64 ms) | 111.39 ms (108.49 ms to 113.21 ms) | 0.105 / 0.267 | 0.970 | 0.953 to 1.010 | 0.997 | 0.971 | 0.979 |
| fragments_window_20k | comparable | 100.86 ms (100.21 ms to 111.25 ms) | 99.16 ms (97.63 ms to 101.56 ms) | 0.221 / 0.075 | 0.989 | 0.838 to 1.071 | 0.989 | 0.977 | 0.973 |
| fragments_stable_40k | comparable | 231.81 ms (225.54 ms to 233.83 ms) | 231.81 ms (225.68 ms to 238.54 ms) | 0.066 / 0.061 | 1.010 | 0.976 to 1.025 | 0.977 | 0.959 | 0.977 |
| fragments_window_40k | comparable | 201.05 ms (199.14 ms to 204.38 ms) | 200.80 ms (199.04 ms to 202.36 ms) | 0.110 / 0.151 | 1.000 | 0.966 to 1.033 | 1.000 | 1.013 | 0.990 |
