# `main` against `main-again`

- Base `main` (`commit:e9dec2352f6f22a981335aa6863a8d0e08847fb4`): seqframe 0.3.0, commit `e9dec2352f6f22a981335aa6863a8d0e08847fb4`, wheel `af4620e617fb76ff`, rustc 1.99.1 (58cf8f9c3 2026-10-13); run `23a67dbdfbd48a13`
  - ordering v1 (`65fee4d3bcc9a157`): 3 blocks of 2 trials after 1 warm-ups
  - Intel(R) Core(TM) i7-8700K CPU @ 3.70GHz, 4 usable CPUs, Debian GNU/Linux 13 (trixie)
- Candidate `main-again` (`commit:e9dec2352f6f22a981335aa6863a8d0e08847fb4`): seqframe 0.3.0, commit `e9dec2352f6f22a981335aa6863a8d0e08847fb4`, wheel `af4620e617fb76ff`, rustc 1.99.1 (58cf8f9c3 2026-10-13); run `23a67dbdfbd48a13`
  - ordering v1 (`65fee4d3bcc9a157`): 3 blocks of 2 trials after 1 warm-ups
  - Intel(R) Core(TM) i7-8700K CPU @ 3.70GHz, 4 usable CPUs, Debian GNU/Linux 13 (trixie)
- Same build: yes, so every ratio below is noise
- Interleaved: yes
- Data `taxi-2025-ordered`: file `ea23ea28d3aedfa7`, nyc_tlc_yellow_2025 v0.2.0, large/ordered; catalog commit `25fb468bf3ab`, manifest `232a0d3035dac88f`, which states the sources `9af277e4c0d3f9de`, `037cba555a73663f`, `20c4b77cce457b7c`, `6f98938de9380a3f`, `7ef46bcd0fceee7f`, `1bea7f5b09c74441`, `1efa6a0458dc6034`, `b982ace703e3564d`, `cd39b9901f01d1fd`, `e1f63caf331bc623`, `2cf2f3127f96d4d5`, `eaba7ff61ebb6453`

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
| year_boundaries_parquet | comparable | 3.789 s (3.780 s to 3.804 s) | 3.787 s (3.772 s to 3.806 s) | 0.062 / 0.077 | 1.000 | 0.990 to 1.003 | 0.999 | 1.000 | 0.984 |
| year_runs_parquet | comparable | 5.010 s (5.001 s to 5.019 s) | 5.052 s (4.996 s to 5.281 s) | 0.080 / 0.065 | 1.010 | 0.994 to 1.076 | 1.009 | n/a | 1.010 |
| year_totals_parquet | comparable | 450.16 ms (444.94 ms to 451.03 ms) | 443.16 ms (442.79 ms to 445.25 ms) | 0.064 / 0.045 | 0.986 | 0.977 to 1.000 | 0.993 | 0.986 | 1.006 |
| year_boundaries_memory | comparable | 5.762 s (5.730 s to 5.778 s) | 5.783 s (5.749 s to 5.833 s) | 0.062 / 0.071 | 1.002 | 0.999 to 1.016 | 1.009 | 1.002 | 1.000 |
| year_runs_memory | comparable | 7.021 s (7.008 s to 7.032 s) | 7.006 s (7.000 s to 7.054 s) | 0.062 / 0.072 | 1.004 | 1.001 to 1.005 | 1.002 | n/a | 1.000 |
| year_totals_memory | comparable | 96.55 ms (95.48 ms to 101.15 ms) | 94.97 ms (94.56 ms to 95.31 ms) | 0.173 / 0.036 | 0.956 | 0.915 to 0.997 | 0.978 | 0.957 | 1.000 |
| year_boundaries_stream | comparable | 2.035 s (2.011 s to 2.276 s) | 2.004 s (2.000 s to 2.009 s) | 0.064 / 0.072 | 0.991 | 0.853 to 0.994 | 0.990 | 0.991 | 0.998 |
| year_runs_stream | comparable | 3.085 s (3.076 s to 3.104 s) | 3.082 s (3.068 s to 3.353 s) | 0.063 / 0.067 | 0.994 | 0.991 to 1.124 | 0.993 | n/a | 1.000 |
| year_totals_stream | comparable | 99.98 ms (99.71 ms to 100.69 ms) | 100.18 ms (99.80 ms to 101.61 ms) | 0.183 / 0.058 | 1.002 | 0.993 to 1.028 | 1.007 | 1.002 | 0.999 |
| arm_withheld_2025 | comparable | 8.412 s (8.156 s to 8.669 s) | 8.266 s (8.072 s to 8.646 s) | 0.074 / 0.063 | 0.981 | 0.921 to 1.044 | 0.981 | 0.981 | 0.932 |
| arm_prefix_2025 | comparable | 9.339 s (9.298 s to 9.377 s) | 9.331 s (9.281 s to 9.558 s) | 0.072 / 0.064 | 1.004 | 0.991 to 1.035 | 1.008 | 1.004 | 1.001 |
| arm_prefix_runs_2025 | comparable | 3.930 s (3.923 s to 3.952 s) | 3.929 s (3.913 s to 3.941 s) | 0.069 / 0.073 | 0.998 | 0.996 to 1.003 | 0.997 | n/a | 0.997 |
