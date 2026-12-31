# `main` against `main-again`

- Base `main` (`commit:e9dec2352f6f22a981335aa6863a8d0e08847fb4`): seqframe 0.3.0, commit `e9dec2352f6f22a981335aa6863a8d0e08847fb4`, wheel `af4620e617fb76ff`, rustc 1.99.1 (58cf8f9c3 2026-10-13); run `c399e5b5bf17e4fc`
  - ordering v1 (`65fee4d3bcc9a157`): 3 blocks of 2 trials after 1 warm-ups
  - Intel(R) Core(TM) i7-8700K CPU @ 3.70GHz, 4 usable CPUs, Debian GNU/Linux 13 (trixie)
- Candidate `main-again` (`commit:e9dec2352f6f22a981335aa6863a8d0e08847fb4`): seqframe 0.3.0, commit `e9dec2352f6f22a981335aa6863a8d0e08847fb4`, wheel `af4620e617fb76ff`, rustc 1.99.1 (58cf8f9c3 2026-10-13); run `c399e5b5bf17e4fc`
  - ordering v1 (`65fee4d3bcc9a157`): 3 blocks of 2 trials after 1 warm-ups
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

- Base layout: target_partitions 1, batch_size 7
- Candidate layout: target_partitions 1, batch_size 7

| Workload | Status | Base wall | Candidate wall | Other CPU (base / candidate) | Wall ratio | Block range | CPU ratio | First output ratio | Peak RSS ratio |
|---|---|---|---|---|---|---|---|---|---|
| fragments_5k | comparable | 4.20 ms (4.19 ms to 4.23 ms) | 4.21 ms (4.17 ms to 4.25 ms) | 0.208 / 0.050 | 1.015 | 0.968 to 1.017 | 1.015 | 1.013 | 0.963 |
| fragments_10k | comparable | 7.44 ms (7.37 ms to 7.46 ms) | 7.45 ms (7.37 ms to 7.49 ms) | 0.079 / 0.150 | 0.993 | 0.982 to 1.014 | 0.993 | 0.986 | 1.037 |
| fragments_20k | comparable | 388.60 ms (380.64 ms to 401.66 ms) | 399.20 ms (383.01 ms to 410.20 ms) | 0.054 / 0.126 | 0.987 | 0.968 to 1.085 | 0.990 | 0.971 | 1.053 |
| fragments_40k | comparable | 1.573 s (1.524 s to 1.616 s) | 1.631 s (1.555 s to 1.680 s) | 0.093 / 0.162 | 1.028 | 1.001 to 1.037 | 1.029 | 1.043 | 1.000 |
| fragments_100k | comparable | 20.133 s (19.727 s to 20.555 s) | 20.261 s (19.681 s to 20.779 s) | 0.086 / 0.084 | 1.004 | 0.989 to 1.010 | 1.003 | 0.987 | 1.028 |
| chunks_10k | comparable | 23.89 ms (23.80 ms to 24.28 ms) | 23.54 ms (23.31 ms to 23.78 ms) | 0.271 / 0.129 | 0.973 | 0.937 to 1.029 | 0.973 | 0.975 | 0.989 |
| fragments_stable_20k | comparable | 8.38 ms (8.29 ms to 8.42 ms) | 8.29 ms (8.15 ms to 8.40 ms) | 0.326 / 0.024 | 0.981 | 0.973 to 0.998 | 0.981 | 0.961 | 1.000 |
| fragments_window_20k | comparable | 16.46 ms (16.23 ms to 16.97 ms) | 16.37 ms (16.22 ms to 16.45 ms) | 0.239 / 0.060 | 0.977 | 0.974 to 1.005 | 0.975 | 0.969 | 0.981 |
| fragments_stable_40k | comparable | 489.38 ms (479.38 ms to 499.24 ms) | 454.46 ms (447.80 ms to 479.45 ms) | 0.099 / 0.161 | 0.954 | 0.945 to 0.959 | 0.952 | 1.003 | 1.001 |
| fragments_window_40k | comparable | 32.17 ms (31.82 ms to 32.22 ms) | 31.48 ms (31.14 ms to 32.10 ms) | 0.099 / 0.146 | 0.985 | 0.983 to 1.025 | 0.985 | 1.011 | 0.970 |
