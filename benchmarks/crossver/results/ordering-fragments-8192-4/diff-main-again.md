# `main` against `main-again`

- Base `main` (`commit:e9dec2352f6f22a981335aa6863a8d0e08847fb4`): seqframe 0.3.0, commit `e9dec2352f6f22a981335aa6863a8d0e08847fb4`, wheel `af4620e617fb76ff`, rustc 1.99.1 (58cf8f9c3 2026-10-13); run `c952028a0da7013e`
  - ordering v1 (`65fee4d3bcc9a157`): 4 blocks of 3 trials after 1 warm-ups
  - Intel(R) Core(TM) i7-8700K CPU @ 3.70GHz, 4 usable CPUs, Debian GNU/Linux 13 (trixie)
- Candidate `main-again` (`commit:e9dec2352f6f22a981335aa6863a8d0e08847fb4`): seqframe 0.3.0, commit `e9dec2352f6f22a981335aa6863a8d0e08847fb4`, wheel `af4620e617fb76ff`, rustc 1.99.1 (58cf8f9c3 2026-10-13); run `c952028a0da7013e`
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

- Base layout: target_partitions 4, batch_size 8192
- Candidate layout: target_partitions 4, batch_size 8192

| Workload | Status | Base wall | Candidate wall | Other CPU (base / candidate) | Wall ratio | Block range | CPU ratio | First output ratio | Peak RSS ratio |
|---|---|---|---|---|---|---|---|---|---|
| fragments_5k | comparable | 1.82 ms (1.73 ms to 1.86 ms) | 1.79 ms (1.73 ms to 1.84 ms) | 0.952 / 0.342 | 0.992 | 0.965 to 1.000 | 0.992 | 0.992 | 1.000 |
| fragments_10k | comparable | 2.29 ms (2.28 ms to 2.33 ms) | 2.30 ms (2.27 ms to 2.32 ms) | 0.000 / 0.000 | 1.007 | 0.924 to 1.023 | 1.007 | 1.004 | 0.983 |
| fragments_20k | comparable | 3.62 ms (3.47 ms to 3.68 ms) | 3.65 ms (3.57 ms to 3.84 ms) | 0.564 / 0.560 | 1.042 | 0.974 to 1.104 | 1.066 | 1.022 | 1.000 |
| fragments_40k | comparable | 5.81 ms (5.66 ms to 5.85 ms) | 5.72 ms (5.55 ms to 5.81 ms) | 0.396 / 0.000 | 0.978 | 0.948 to 1.001 | 1.009 | 0.978 | 1.029 |
| fragments_100k | comparable | 11.53 ms (11.35 ms to 11.71 ms) | 11.77 ms (11.41 ms to 12.11 ms) | 0.249 / 0.163 | 1.007 | 0.998 to 1.032 | 0.996 | 1.023 | 1.032 |
| chunks_10k | comparable | 20.30 ms (20.15 ms to 20.96 ms) | 21.01 ms (20.59 ms to 21.86 ms) | 0.282 / 0.159 | 1.035 | 0.978 to 1.108 | 1.012 | 1.035 | 0.999 |
| chunks_100k | comparable | 629.78 ms (613.01 ms to 636.09 ms) | 628.45 ms (624.22 ms to 636.95 ms) | 0.056 / 0.080 | 0.994 | 0.989 to 1.004 | 0.998 | 0.987 | 1.005 |
| fragments_stable_20k | comparable | 1.53 ms (1.30 ms to 1.55 ms) | 1.51 ms (1.29 ms to 1.55 ms) | 0.000 / 0.661 | 0.993 | 0.969 to 1.037 | 1.002 | 0.987 | 0.954 |
| fragments_window_20k | comparable | 1.77 ms (1.71 ms to 1.87 ms) | 1.75 ms (1.70 ms to 1.77 ms) | 0.000 / 0.000 | 0.974 | 0.848 to 1.048 | 0.975 | 0.988 | 0.974 |
| fragments_stable_40k | comparable | 2.68 ms (2.62 ms to 2.72 ms) | 2.65 ms (2.52 ms to 2.75 ms) | 0.459 / 0.485 | 0.998 | 0.931 to 1.028 | 0.985 | 0.973 | 1.025 |
| fragments_window_40k | comparable | 2.57 ms (2.54 ms to 2.59 ms) | 2.76 ms (2.55 ms to 2.91 ms) | 0.222 / 0.534 | 1.062 | 0.979 to 1.217 | 1.061 | 1.030 | 0.949 |
