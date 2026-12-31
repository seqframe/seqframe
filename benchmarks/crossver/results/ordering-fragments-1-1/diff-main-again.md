# `main` against `main-again`

- Base `main` (`commit:e9dec2352f6f22a981335aa6863a8d0e08847fb4`): seqframe 0.3.0, commit `e9dec2352f6f22a981335aa6863a8d0e08847fb4`, wheel `af4620e617fb76ff`, rustc 1.99.1 (58cf8f9c3 2026-10-13); run `bcefa12b87df80ac`
  - ordering v1 (`65fee4d3bcc9a157`): 2 blocks of 1 trials after 1 warm-ups
  - Intel(R) Core(TM) i7-8700K CPU @ 3.70GHz, 4 usable CPUs, Debian GNU/Linux 13 (trixie)
- Candidate `main-again` (`commit:e9dec2352f6f22a981335aa6863a8d0e08847fb4`): seqframe 0.3.0, commit `e9dec2352f6f22a981335aa6863a8d0e08847fb4`, wheel `af4620e617fb76ff`, rustc 1.99.1 (58cf8f9c3 2026-10-13); run `bcefa12b87df80ac`
  - ordering v1 (`65fee4d3bcc9a157`): 2 blocks of 1 trials after 1 warm-ups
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

- Base layout: target_partitions 1, batch_size 1
- Candidate layout: target_partitions 1, batch_size 1

| Workload | Status | Base wall | Candidate wall | Other CPU (base / candidate) | Wall ratio | Block range | CPU ratio | First output ratio | Peak RSS ratio |
|---|---|---|---|---|---|---|---|---|---|
| fragments_5k | comparable | 21.35 ms (21.23 ms to 21.46 ms) | 21.69 ms (21.61 ms to 21.78 ms) | 0.068 / 0.063 | 1.017 | 0.998 to 1.035 | 1.016 | 1.019 | 1.052 |
| fragments_10k | comparable | 42.53 ms (42.35 ms to 42.71 ms) | 42.82 ms (42.16 ms to 43.47 ms) | 0.097 / 0.059 | 1.007 | 0.968 to 1.046 | 1.007 | 1.032 | 0.999 |
| fragments_20k | comparable | 21.900 s (21.792 s to 22.008 s) | 21.806 s (21.782 s to 21.831 s) | 0.077 / 0.104 | 0.996 | 0.988 to 1.003 | 0.996 | 1.004 | 0.975 |
| fragments_40k | comparable | 122.815 s (122.534 s to 123.096 s) | 122.365 s (122.305 s to 122.425 s) | 0.077 / 0.074 | 0.996 | 0.991 to 1.002 | 0.996 | 0.979 | 0.998 |
| chunks_10k | comparable | 47.84 ms (47.66 ms to 48.03 ms) | 52.28 ms (51.08 ms to 53.48 ms) | 0.009 / 0.235 | 1.092 | 1.051 to 1.134 | 1.092 | 1.102 | 1.012 |
| fragments_stable_20k | comparable | 54.63 ms (54.37 ms to 54.89 ms) | 52.92 ms (52.70 ms to 53.14 ms) | 0.046 / 0.126 | 0.969 | 0.952 to 0.986 | 0.969 | 0.967 | 0.978 |
| fragments_window_20k | comparable | 103.07 ms (100.80 ms to 105.34 ms) | 100.58 ms (99.56 ms to 101.59 ms) | 0.267 / 0.078 | 0.977 | 0.954 to 1.000 | 0.977 | 1.013 | 1.007 |
| fragments_stable_40k | comparable | 50.585 s (50.559 s to 50.612 s) | 50.037 s (50.028 s to 50.047 s) | 0.071 / 0.077 | 0.989 | 0.988 to 0.991 | 0.989 | 1.025 | 1.021 |
| fragments_window_40k | comparable | 221.26 ms (210.71 ms to 231.82 ms) | 202.52 ms (201.62 ms to 203.41 ms) | 0.123 / 0.099 | 0.924 | 0.828 to 1.021 | 0.925 | 0.940 | 1.016 |
