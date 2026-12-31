# `main` against `main-again`

- Base `main` (`commit:e9dec2352f6f22a981335aa6863a8d0e08847fb4`): seqframe 0.3.0, commit `e9dec2352f6f22a981335aa6863a8d0e08847fb4`, wheel `af4620e617fb76ff`, rustc 1.99.1 (58cf8f9c3 2026-10-13); run `125fa9b290f35281`
  - ordering v1 (`65fee4d3bcc9a157`): 4 blocks of 3 trials after 1 warm-ups
  - Intel(R) Core(TM) i7-8700K CPU @ 3.70GHz, 4 usable CPUs, Debian GNU/Linux 13 (trixie)
- Candidate `main-again` (`commit:e9dec2352f6f22a981335aa6863a8d0e08847fb4`): seqframe 0.3.0, commit `e9dec2352f6f22a981335aa6863a8d0e08847fb4`, wheel `af4620e617fb76ff`, rustc 1.99.1 (58cf8f9c3 2026-10-13); run `125fa9b290f35281`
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

- Base layout: target_partitions 4, batch_size 1048576
- Candidate layout: target_partitions 4, batch_size 1048576

| Workload | Status | Base wall | Candidate wall | Other CPU (base / candidate) | Wall ratio | Block range | CPU ratio | First output ratio | Peak RSS ratio |
|---|---|---|---|---|---|---|---|---|---|
| batches_lag | comparable | 221.00 ms (217.87 ms to 224.55 ms) | 233.74 ms (218.48 ms to 247.03 ms) | 0.798 / 0.142 | 1.057 | 0.920 to 1.142 | 1.057 | 1.050 | 1.001 |
| batches_runs | comparable | 365.15 ms (362.61 ms to 367.19 ms) | 368.05 ms (361.97 ms to 372.04 ms) | 0.490 / 0.861 | 1.007 | 0.991 to 1.019 | 1.006 | n/a | 0.989 |
| batches_totals | comparable | 16.00 ms (13.07 ms to 17.15 ms) | 12.65 ms (12.35 ms to 14.51 ms) | 0.346 / 0.324 | 0.967 | 0.735 to 1.130 | 1.023 | 0.967 | 0.989 |
