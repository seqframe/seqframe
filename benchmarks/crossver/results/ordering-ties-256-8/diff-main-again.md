# `main` against `main-again`

- Base `main` (`commit:e9dec2352f6f22a981335aa6863a8d0e08847fb4`): seqframe 0.3.0, commit `e9dec2352f6f22a981335aa6863a8d0e08847fb4`, wheel `af4620e617fb76ff`, rustc 1.99.1 (58cf8f9c3 2026-10-13); run `801b19ff0b28c5c1`
  - ordering v1 (`65fee4d3bcc9a157`): 4 blocks of 3 trials after 1 warm-ups
  - Intel(R) Core(TM) i7-8700K CPU @ 3.70GHz, 4 usable CPUs, Debian GNU/Linux 13 (trixie)
- Candidate `main-again` (`commit:e9dec2352f6f22a981335aa6863a8d0e08847fb4`): seqframe 0.3.0, commit `e9dec2352f6f22a981335aa6863a8d0e08847fb4`, wheel `af4620e617fb76ff`, rustc 1.99.1 (58cf8f9c3 2026-10-13); run `801b19ff0b28c5c1`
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

- Base layout: target_partitions 8, batch_size 256
- Candidate layout: target_partitions 8, batch_size 256

| Workload | Status | Base wall | Candidate wall | Other CPU (base / candidate) | Wall ratio | Block range | CPU ratio | First output ratio | Peak RSS ratio |
|---|---|---|---|---|---|---|---|---|---|
| ties_declared_parquet | comparable | 218.78 ms (215.47 ms to 225.73 ms) | 216.75 ms (214.18 ms to 220.63 ms) | 0.302 / 1.057 | 1.000 | 0.978 to 1.160 | 1.004 | 0.886 | 1.003 |
| ties_filter_parquet | comparable | 229.38 ms (226.95 ms to 233.33 ms) | 227.88 ms (227.16 ms to 229.05 ms) | 0.309 / 0.163 | 0.985 | 0.978 to 0.999 | 0.986 | 1.086 | 0.998 |
| ties_declared_memory | comparable | 1.067 s (1.053 s to 1.080 s) | 1.088 s (1.062 s to 1.101 s) | 0.174 / 0.130 | 1.004 | 0.986 to 1.025 | 1.003 | 1.013 | 0.999 |
| ties_filter_memory | comparable | 1.066 s (1.055 s to 1.078 s) | 1.050 s (1.039 s to 1.063 s) | 0.162 / 0.141 | 0.990 | 0.979 to 0.999 | 0.993 | 0.988 | 1.000 |
| ties_declared_stream | comparable | 30.54 ms (30.11 ms to 31.29 ms) | 30.10 ms (29.92 ms to 30.33 ms) | 0.377 / 0.271 | 0.974 | 0.952 to 1.010 | 0.975 | 0.957 | 0.993 |
| ties_filter_stream | wrong result | wrong result | wrong result | 0.269 / 0.220 | suppressed |  |  |  |  |

- `ties_filter_stream`: base: column total_amount, row 727483: 56.65, expected -56.65
- `ties_filter_stream`: candidate: column total_amount, row 727483: 56.65, expected -56.65
