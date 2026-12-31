# `main` against `main-again`

- Base `main` (`commit:e9dec2352f6f22a981335aa6863a8d0e08847fb4`): seqframe 0.3.0, commit `e9dec2352f6f22a981335aa6863a8d0e08847fb4`, wheel `af4620e617fb76ff`, rustc 1.99.1 (58cf8f9c3 2026-10-13); run `8fe115cfc6f1341b`
  - ordering v1 (`65fee4d3bcc9a157`): 4 blocks of 3 trials after 1 warm-ups
  - Intel(R) Core(TM) i7-8700K CPU @ 3.70GHz, 4 usable CPUs, Debian GNU/Linux 13 (trixie)
- Candidate `main-again` (`commit:e9dec2352f6f22a981335aa6863a8d0e08847fb4`): seqframe 0.3.0, commit `e9dec2352f6f22a981335aa6863a8d0e08847fb4`, wheel `af4620e617fb76ff`, rustc 1.99.1 (58cf8f9c3 2026-10-13); run `8fe115cfc6f1341b`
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

- Base layout: target_partitions 4, batch_size 128
- Candidate layout: target_partitions 4, batch_size 128

| Workload | Status | Base wall | Candidate wall | Other CPU (base / candidate) | Wall ratio | Block range | CPU ratio | First output ratio | Peak RSS ratio |
|---|---|---|---|---|---|---|---|---|---|
| events_lag_parquet | comparable | 1.013 s (1.007 s to 1.020 s) | 996.26 ms (986.98 ms to 1.006 s) | 0.050 / 0.064 | 0.983 | 0.982 to 0.986 | 0.981 | 0.925 | 0.962 |
| events_runs_parquet | comparable | 293.03 ms (290.68 ms to 296.34 ms) | 293.21 ms (292.10 ms to 294.64 ms) | 0.007 / 0.039 | 0.999 | 0.967 to 1.017 | 1.002 | n/a | 1.000 |
| events_match_count_parquet | comparable | 246.51 ms (244.59 ms to 249.42 ms) | 246.36 ms (244.67 ms to 249.59 ms) | 0.036 / 0.233 | 1.002 | 0.982 to 1.029 | 1.009 | n/a | 0.997 |
| events_lag_memory | comparable | 1.277 s (1.269 s to 1.289 s) | 1.286 s (1.267 s to 1.295 s) | 0.164 / 0.157 | 1.008 | 0.975 to 1.025 | 1.009 | 1.053 | 0.999 |
| events_runs_memory | comparable | 898.64 ms (890.09 ms to 905.46 ms) | 896.76 ms (890.59 ms to 910.26 ms) | 0.060 / 0.071 | 1.006 | 0.971 to 1.009 | 1.002 | n/a | 1.001 |
| events_match_count_memory | comparable | 188.48 ms (186.98 ms to 190.20 ms) | 187.83 ms (187.18 ms to 189.06 ms) | 0.076 / 0.120 | 0.996 | 0.982 to 1.016 | 0.993 | n/a | 1.000 |
| events_lag_stream | comparable | 858.13 ms (853.19 ms to 875.15 ms) | 852.78 ms (852.01 ms to 862.86 ms) | 0.241 / 0.201 | 0.992 | 0.974 to 1.009 | 0.992 | 0.990 | 0.999 |
| events_runs_stream | comparable | 148.77 ms (147.85 ms to 152.09 ms) | 156.09 ms (150.17 ms to 157.62 ms) | 0.000 / 0.126 | 1.057 | 0.951 to 1.063 | 1.028 | n/a | 1.001 |
| events_match_count_stream | comparable | 204.01 ms (202.32 ms to 205.80 ms) | 203.62 ms (202.69 ms to 204.87 ms) | 0.133 / 0.153 | 0.994 | 0.978 to 1.027 | 0.987 | n/a | 0.999 |
