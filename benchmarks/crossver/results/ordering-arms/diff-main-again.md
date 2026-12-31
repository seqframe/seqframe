# `main` against `main-again`

- Base `main` (`commit:e9dec2352f6f22a981335aa6863a8d0e08847fb4`): seqframe 0.3.0, commit `e9dec2352f6f22a981335aa6863a8d0e08847fb4`, wheel `af4620e617fb76ff`, rustc 1.99.1 (58cf8f9c3 2026-10-13); run `6dbebc199a9c9e8f`
  - ordering v1 (`65fee4d3bcc9a157`): 4 blocks of 3 trials after 1 warm-ups
  - Intel(R) Core(TM) i7-8700K CPU @ 3.70GHz, 4 usable CPUs, Debian GNU/Linux 13 (trixie)
- Candidate `main-again` (`commit:e9dec2352f6f22a981335aa6863a8d0e08847fb4`): seqframe 0.3.0, commit `e9dec2352f6f22a981335aa6863a8d0e08847fb4`, wheel `af4620e617fb76ff`, rustc 1.99.1 (58cf8f9c3 2026-10-13); run `6dbebc199a9c9e8f`
  - ordering v1 (`65fee4d3bcc9a157`): 4 blocks of 3 trials after 1 warm-ups
  - Intel(R) Core(TM) i7-8700K CPU @ 3.70GHz, 4 usable CPUs, Debian GNU/Linux 13 (trixie)
- Same build: yes, so every ratio below is noise
- Interleaved: yes
- Data `taxi-2023-original`: file `88d6d0d7a1491ac8`, nyc_tlc_yellow_2023 v0.2.0, large/original; catalog commit `25fb468bf3ab`, manifest `6bf9ddecb8e78605`, which states the sources `32df6f67578fa86c`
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
| arm_original_2023 | comparable | 472.56 ms (428.57 ms to 515.28 ms) | 460.60 ms (425.72 ms to 505.29 ms) | 0.546 / 0.853 | 0.974 | 0.953 to 1.054 | 0.982 | 1.002 | 0.978 |
| arm_withheld_2023 | comparable | 365.44 ms (348.08 ms to 405.30 ms) | 369.44 ms (357.19 ms to 390.67 ms) | 0.430 / 0.864 | 1.023 | 0.923 to 1.089 | 1.004 | 1.082 | 1.039 |
| arm_prefix_2023 | comparable | 454.67 ms (443.13 ms to 538.75 ms) | 437.47 ms (417.63 ms to 453.13 ms) | 0.181 / 0.162 | 0.888 | 0.841 to 0.989 | 0.901 | 0.934 | 0.937 |
| arm_prefix_runs_2023 | comparable | 289.50 ms (274.37 ms to 307.97 ms) | 293.79 ms (288.74 ms to 307.56 ms) | 0.079 / 0.603 | 1.016 | 0.927 to 1.069 | 1.015 | n/a | 1.010 |
| arm_manifest_2023 | comparable | 353.01 ms (335.76 ms to 375.15 ms) | 359.72 ms (341.33 ms to 369.55 ms) | 0.763 / 0.174 | 1.020 | 0.971 to 1.040 | 1.025 | 1.201 | 1.018 |
| ties_original | comparable | 362.18 ms (343.84 ms to 445.66 ms) | 391.61 ms (367.74 ms to 401.85 ms) | 0.613 / 0.134 | 1.004 | 0.877 to 1.076 | 0.980 | 0.842 | 0.998 |
| ties_withheld | comparable | 222.60 ms (212.07 ms to 249.44 ms) | 220.84 ms (211.54 ms to 234.86 ms) | 0.707 / 0.068 | 0.951 | 0.839 to 1.003 | 0.951 | 1.093 | 1.015 |
| opposite_order | comparable | 634.78 ms (620.67 ms to 665.71 ms) | 642.25 ms (619.23 ms to 675.21 ms) | 0.434 / 0.497 | 1.019 | 0.880 to 1.099 | 0.989 | 1.062 | 1.111 |
