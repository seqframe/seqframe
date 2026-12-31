# `main` against `main-again`

- Base `main` (`commit:e9dec2352f6f22a981335aa6863a8d0e08847fb4`): seqframe 0.3.0, commit `e9dec2352f6f22a981335aa6863a8d0e08847fb4`, wheel `af4620e617fb76ff`, rustc 1.99.1 (58cf8f9c3 2026-10-13); run `465e8126e285e7d4`
  - ordering v1 (`65fee4d3bcc9a157`): 4 blocks of 3 trials after 1 warm-ups
  - Intel(R) Core(TM) i7-8700K CPU @ 3.70GHz, 4 usable CPUs, Debian GNU/Linux 13 (trixie)
- Candidate `main-again` (`commit:e9dec2352f6f22a981335aa6863a8d0e08847fb4`): seqframe 0.3.0, commit `e9dec2352f6f22a981335aa6863a8d0e08847fb4`, wheel `af4620e617fb76ff`, rustc 1.99.1 (58cf8f9c3 2026-10-13); run `465e8126e285e7d4`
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

- Base layout: target_partitions 4, batch_size 800000
- Candidate layout: target_partitions 4, batch_size 800000

| Workload | Status | Base wall | Candidate wall | Other CPU (base / candidate) | Wall ratio | Block range | CPU ratio | First output ratio | Peak RSS ratio |
|---|---|---|---|---|---|---|---|---|---|
| batches_lag | comparable | 370.13 ms (350.98 ms to 376.47 ms) | 354.66 ms (346.57 ms to 363.24 ms) | 0.109 / 0.516 | 0.976 | 0.935 to 0.991 | 0.973 | 0.970 | 0.994 |
| batches_runs | comparable | 493.47 ms (468.96 ms to 515.19 ms) | 455.88 ms (448.62 ms to 469.65 ms) | 0.176 / 0.406 | 0.906 | 0.886 to 0.990 | 0.922 | n/a | 0.988 |
| batches_totals | comparable | 10.80 ms (10.08 ms to 12.97 ms) | 10.84 ms (10.51 ms to 13.56 ms) | 0.500 / 0.563 | 1.088 | 0.981 to 1.190 | 1.110 | 1.083 | 1.009 |
