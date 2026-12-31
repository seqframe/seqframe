# `main` against `main-again`

- Base `main` (`commit:e9dec2352f6f22a981335aa6863a8d0e08847fb4`): seqframe 0.3.0, commit `e9dec2352f6f22a981335aa6863a8d0e08847fb4`, wheel `af4620e617fb76ff`, rustc 1.99.1 (58cf8f9c3 2026-10-13); run `9b5fb2326f7e477a`
  - ordering v1 (`65fee4d3bcc9a157`): 4 blocks of 3 trials after 1 warm-ups
  - Intel(R) Core(TM) i7-8700K CPU @ 3.70GHz, 4 usable CPUs, Debian GNU/Linux 13 (trixie)
- Candidate `main-again` (`commit:e9dec2352f6f22a981335aa6863a8d0e08847fb4`): seqframe 0.3.0, commit `e9dec2352f6f22a981335aa6863a8d0e08847fb4`, wheel `af4620e617fb76ff`, rustc 1.99.1 (58cf8f9c3 2026-10-13); run `9b5fb2326f7e477a`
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

- Base layout: target_partitions 8, batch_size 8192
- Candidate layout: target_partitions 8, batch_size 8192

| Workload | Status | Base wall | Candidate wall | Other CPU (base / candidate) | Wall ratio | Block range | CPU ratio | First output ratio | Peak RSS ratio |
|---|---|---|---|---|---|---|---|---|---|
| batches_lag | comparable | 241.80 ms (239.43 ms to 256.10 ms) | 242.01 ms (240.24 ms to 249.34 ms) | 0.113 / 0.361 | 1.008 | 0.984 to 1.028 | 1.010 | 0.988 | 0.990 |
| batches_runs | comparable | 405.03 ms (400.74 ms to 414.32 ms) | 413.21 ms (401.26 ms to 426.63 ms) | 0.639 / 0.736 | 1.006 | 0.993 to 1.067 | 0.995 | n/a | 0.996 |
| batches_totals | comparable | 7.33 ms (7.23 ms to 7.41 ms) | 7.42 ms (7.30 ms to 7.57 ms) | 0.430 / 0.388 | 1.008 | 0.953 to 1.047 | 1.014 | 1.011 | 1.005 |
