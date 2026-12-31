# `main` against `main-again`

- Base `main` (`commit:e9dec2352f6f22a981335aa6863a8d0e08847fb4`): seqframe 0.3.0, commit `e9dec2352f6f22a981335aa6863a8d0e08847fb4`, wheel `af4620e617fb76ff`, rustc 1.99.1 (58cf8f9c3 2026-10-13); run `176dbda39735c8bf`
  - ordering v1 (`65fee4d3bcc9a157`): 4 blocks of 3 trials after 1 warm-ups
  - Intel(R) Core(TM) i7-8700K CPU @ 3.70GHz, 4 usable CPUs, Debian GNU/Linux 13 (trixie)
- Candidate `main-again` (`commit:e9dec2352f6f22a981335aa6863a8d0e08847fb4`): seqframe 0.3.0, commit `e9dec2352f6f22a981335aa6863a8d0e08847fb4`, wheel `af4620e617fb76ff`, rustc 1.99.1 (58cf8f9c3 2026-10-13); run `176dbda39735c8bf`
  - ordering v1 (`65fee4d3bcc9a157`): 4 blocks of 3 trials after 1 warm-ups
  - Intel(R) Core(TM) i7-8700K CPU @ 3.70GHz, 4 usable CPUs, Debian GNU/Linux 13 (trixie)
- Same build: yes, so every ratio below is noise
- Interleaved: yes
- Data `github-ordered`: file `8fc4119966aed391`, gh_archive_2024_01 v0.2.0, large/ordered; catalog commit `25fb468bf3ab`, manifest `e645c7bf4fbd5c87`, which states the sources `0212afd8187544d4`, `2e7a8d9317e0e096`, `c95058ad215b7fb7`, `5fb7b0cacd66b977`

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
| events_lag_parquet | comparable | 166.08 ms (158.48 ms to 168.41 ms) | 166.99 ms (165.21 ms to 171.74 ms) | 0.168 / 0.610 | 1.021 | 0.963 to 1.038 | 1.024 | 0.971 | 0.976 |
| events_runs_parquet | comparable | 127.53 ms (120.58 ms to 132.95 ms) | 120.53 ms (119.52 ms to 121.56 ms) | 1.137 / 0.141 | 0.951 | 0.907 to 1.010 | 0.954 | n/a | 0.990 |
| events_match_rows_parquet | comparable | 106.48 ms (106.25 ms to 108.13 ms) | 107.61 ms (106.48 ms to 110.23 ms) | 0.098 / 0.231 | 1.026 | 0.996 to 1.033 | 0.995 | 1.011 | 1.012 |
| events_match_count_parquet | comparable | 38.30 ms (37.65 ms to 39.30 ms) | 38.18 ms (37.23 ms to 38.67 ms) | 0.392 / 0.139 | 0.997 | 0.944 to 1.026 | 1.003 | n/a | 1.001 |
| events_lag_memory | comparable | 157.14 ms (154.25 ms to 165.12 ms) | 154.79 ms (152.61 ms to 158.22 ms) | 0.100 / 0.968 | 0.981 | 0.931 to 1.063 | 0.985 | 1.009 | 1.015 |
| events_runs_memory | comparable | 142.24 ms (140.38 ms to 145.73 ms) | 142.09 ms (140.76 ms to 144.17 ms) | 0.288 / 0.051 | 0.997 | 0.957 to 1.027 | 1.001 | n/a | 1.000 |
| events_match_rows_memory | comparable | 32.33 ms (32.01 ms to 37.15 ms) | 31.90 ms (31.40 ms to 32.55 ms) | 0.090 / 0.212 | 0.983 | 0.864 to 1.031 | 0.995 | 0.988 | 0.998 |
| events_match_count_memory | comparable | 22.25 ms (22.19 ms to 22.34 ms) | 22.25 ms (22.22 ms to 22.36 ms) | 0.131 / 0.077 | 1.001 | 0.996 to 1.012 | 1.000 | n/a | 0.999 |
| events_lag_stream | comparable | 107.55 ms (103.74 ms to 109.30 ms) | 107.09 ms (104.87 ms to 111.33 ms) | 0.069 / 0.226 | 0.993 | 0.974 to 1.042 | 0.990 | 0.925 | 1.010 |
| events_runs_stream | comparable | 73.32 ms (71.63 ms to 80.61 ms) | 73.85 ms (71.04 ms to 75.32 ms) | 0.860 / 0.032 | 0.986 | 0.859 to 1.125 | 0.989 | n/a | 1.000 |
| events_match_rows_stream | comparable | 33.49 ms (32.59 ms to 34.44 ms) | 32.75 ms (31.99 ms to 34.40 ms) | 0.104 / 0.087 | 1.009 | 0.862 to 1.046 | 1.001 | 0.979 | 0.997 |
| events_match_count_stream | comparable | 24.15 ms (23.27 ms to 26.13 ms) | 23.69 ms (23.31 ms to 24.15 ms) | 0.100 / 0.363 | 0.974 | 0.772 to 1.013 | 0.992 | n/a | 1.002 |
