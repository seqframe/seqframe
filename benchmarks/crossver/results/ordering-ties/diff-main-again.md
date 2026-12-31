# `main` against `main-again`

- Base `main` (`commit:e9dec2352f6f22a981335aa6863a8d0e08847fb4`): seqframe 0.3.0, commit `e9dec2352f6f22a981335aa6863a8d0e08847fb4`, wheel `af4620e617fb76ff`, rustc 1.99.1 (58cf8f9c3 2026-10-13); run `9393b52f68bdca6c`
  - ordering v1 (`65fee4d3bcc9a157`): 4 blocks of 3 trials after 1 warm-ups
  - Intel(R) Core(TM) i7-8700K CPU @ 3.70GHz, 4 usable CPUs, Debian GNU/Linux 13 (trixie)
- Candidate `main-again` (`commit:e9dec2352f6f22a981335aa6863a8d0e08847fb4`): seqframe 0.3.0, commit `e9dec2352f6f22a981335aa6863a8d0e08847fb4`, wheel `af4620e617fb76ff`, rustc 1.99.1 (58cf8f9c3 2026-10-13); run `9393b52f68bdca6c`
  - ordering v1 (`65fee4d3bcc9a157`): 4 blocks of 3 trials after 1 warm-ups
  - Intel(R) Core(TM) i7-8700K CPU @ 3.70GHz, 4 usable CPUs, Debian GNU/Linux 13 (trixie)
- Same build: yes, so every ratio below is noise
- Interleaved: yes
- Data `taxi-2023-ordered`: file `3a6baba762a1d20e`, nyc_tlc_yellow_2023 v0.2.0, large/ordered; catalog commit `25fb468bf3ab`, manifest `6bf9ddecb8e78605`, which states the sources `32df6f67578fa86c`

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
| ties_declared_parquet | comparable | 127.66 ms (121.69 ms to 128.87 ms) | 127.55 ms (126.26 ms to 131.32 ms) | 0.342 / 1.001 | 1.016 | 0.969 to 1.059 | 1.021 | 1.083 | 0.989 |
| ties_filter_parquet | comparable | 134.09 ms (132.75 ms to 138.39 ms) | 134.43 ms (133.75 ms to 139.19 ms) | 1.208 / 0.120 | 0.998 | 0.989 to 1.096 | 1.002 | 1.098 | 0.983 |
| ties_declared_memory | comparable | 151.07 ms (150.29 ms to 154.18 ms) | 153.83 ms (151.16 ms to 155.34 ms) | 0.190 / 0.203 | 1.021 | 0.966 to 1.037 | 0.996 | 0.992 | 1.000 |
| ties_filter_memory | comparable | 130.15 ms (128.97 ms to 132.43 ms) | 132.05 ms (131.06 ms to 135.14 ms) | 0.102 / 0.477 | 1.017 | 0.970 to 1.081 | 0.997 | 1.007 | 0.987 |
| ties_declared_stream | comparable | 1.55 ms (1.53 ms to 1.56 ms) | 1.53 ms (1.53 ms to 1.54 ms) | 0.364 / 0.214 | 0.983 | 0.981 to 1.015 | 0.983 | 1.000 | 1.000 |
| ties_filter_stream | comparable | 73.85 ms (69.76 ms to 83.49 ms) | 72.86 ms (69.51 ms to 81.04 ms) | 0.064 / 0.113 | 0.986 | 0.926 to 1.004 | 0.993 | 1.054 | 0.997 |
