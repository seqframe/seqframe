# `main` against `main-again`

- Base `main` (`commit:e9dec2352f6f22a981335aa6863a8d0e08847fb4`): seqframe 0.3.0, commit `e9dec2352f6f22a981335aa6863a8d0e08847fb4`, wheel `af4620e617fb76ff`, rustc 1.99.1 (58cf8f9c3 2026-10-13); run `bdd4cc090a9cf331`
  - ordering v1 (`65fee4d3bcc9a157`): 3 blocks of 2 trials after 1 warm-ups
  - Intel(R) Core(TM) i7-8700K CPU @ 3.70GHz, 4 usable CPUs, Debian GNU/Linux 13 (trixie)
- Candidate `main-again` (`commit:e9dec2352f6f22a981335aa6863a8d0e08847fb4`): seqframe 0.3.0, commit `e9dec2352f6f22a981335aa6863a8d0e08847fb4`, wheel `af4620e617fb76ff`, rustc 1.99.1 (58cf8f9c3 2026-10-13); run `bdd4cc090a9cf331`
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

- Base layout: target_partitions 4, batch_size 7
- Candidate layout: target_partitions 4, batch_size 7

| Workload | Status | Base wall | Candidate wall | Other CPU (base / candidate) | Wall ratio | Block range | CPU ratio | First output ratio | Peak RSS ratio |
|---|---|---|---|---|---|---|---|---|---|
| fragments_5k | comparable | 8.38 ms (8.09 ms to 8.53 ms) | 8.13 ms (7.96 ms to 8.37 ms) | 0.064 / 0.401 | 0.979 | 0.974 to 1.043 | 1.017 | 0.990 | 1.007 |
| fragments_10k | comparable | 13.99 ms (13.63 ms to 14.20 ms) | 14.23 ms (13.96 ms to 14.45 ms) | 0.249 / 0.159 | 1.013 | 1.005 to 1.073 | 1.002 | 1.038 | 0.991 |
| fragments_20k | comparable | 27.23 ms (26.49 ms to 28.13 ms) | 29.28 ms (27.49 ms to 32.64 ms) | 0.088 / 0.455 | 1.050 | 0.990 to 1.258 | 1.021 | 1.146 | 1.016 |
| fragments_40k | comparable | 372.55 ms (371.34 ms to 386.81 ms) | 373.06 ms (361.01 ms to 386.72 ms) | 1.070 / 0.365 | 1.015 | 0.950 to 1.023 | 1.007 | 0.957 | 1.013 |
| fragments_100k | comparable | 2.782 s (2.775 s to 2.808 s) | 2.757 s (2.738 s to 2.788 s) | 0.194 / 0.224 | 0.991 | 0.988 to 1.005 | 1.000 | 0.984 | 0.996 |
| chunks_10k | comparable | 31.36 ms (30.50 ms to 31.57 ms) | 30.29 ms (29.12 ms to 31.03 ms) | 0.128 / 0.366 | 0.970 | 0.935 to 1.043 | 0.995 | 0.955 | 0.998 |
| fragments_stable_20k | comparable | 18.59 ms (17.15 ms to 19.07 ms) | 18.20 ms (17.27 ms to 18.94 ms) | 0.775 / 0.177 | 1.013 | 0.940 to 1.046 | 1.033 | 1.097 | 1.035 |
| fragments_window_20k | comparable | 16.21 ms (16.03 ms to 16.50 ms) | 16.35 ms (16.16 ms to 16.50 ms) | 0.066 / 0.285 | 0.993 | 0.989 to 1.043 | 0.993 | 1.000 | 1.019 |
| fragments_stable_40k | comparable | 34.32 ms (32.91 ms to 35.27 ms) | 32.87 ms (32.45 ms to 34.26 ms) | 0.082 / 0.249 | 0.978 | 0.957 to 1.014 | 0.986 | 0.993 | 0.998 |
| fragments_window_40k | comparable | 32.70 ms (31.92 ms to 33.83 ms) | 32.23 ms (31.52 ms to 33.58 ms) | 0.433 / 0.409 | 1.010 | 0.822 to 1.018 | 1.009 | 1.016 | 0.985 |
