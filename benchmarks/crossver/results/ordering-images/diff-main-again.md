# `main` against `main-again`

- Base `main` (`commit:e9dec2352f6f22a981335aa6863a8d0e08847fb4`): seqframe 0.3.0, commit `e9dec2352f6f22a981335aa6863a8d0e08847fb4`, wheel `af4620e617fb76ff`, rustc 1.99.1 (58cf8f9c3 2026-10-13); run `ae2837247fbd6edb`
  - ordering v1 (`65fee4d3bcc9a157`): 4 blocks of 3 trials after 1 warm-ups
  - Intel(R) Core(TM) i7-8700K CPU @ 3.70GHz, 4 usable CPUs, Debian GNU/Linux 13 (trixie)
- Candidate `main-again` (`commit:e9dec2352f6f22a981335aa6863a8d0e08847fb4`): seqframe 0.3.0, commit `e9dec2352f6f22a981335aa6863a8d0e08847fb4`, wheel `af4620e617fb76ff`, rustc 1.99.1 (58cf8f9c3 2026-10-13); run `ae2837247fbd6edb`
  - ordering v1 (`65fee4d3bcc9a157`): 4 blocks of 3 trials after 1 warm-ups
  - Intel(R) Core(TM) i7-8700K CPU @ 3.70GHz, 4 usable CPUs, Debian GNU/Linux 13 (trixie)
- Same build: yes, so every ratio below is noise
- Interleaved: yes
- Data `clocks-1m`: file `b6e26502a1a6d555`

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
| image_sort_id_plus_one | comparable | 98.34 ms (96.89 ms to 100.11 ms) | 98.06 ms (93.74 ms to 101.49 ms) | 0.082 / 0.900 | 0.969 | 0.913 to 1.043 | 1.009 | 0.975 | 0.976 |
| image_sort_alias | comparable | 94.80 ms (90.36 ms to 98.48 ms) | 96.71 ms (94.70 ms to 102.50 ms) | 0.062 / 0.478 | 1.056 | 0.977 to 1.065 | 0.995 | 1.035 | 1.007 |
| image_sort_minute_utc | comparable | 115.75 ms (113.98 ms to 117.87 ms) | 115.82 ms (114.48 ms to 118.01 ms) | 1.518 / 0.160 | 0.999 | 0.969 to 1.062 | 1.014 | 1.000 | 1.002 |
| image_sort_minute_local | comparable | 179.36 ms (178.31 ms to 180.84 ms) | 177.78 ms (176.57 ms to 179.36 ms) | 0.100 / 0.095 | 0.989 | 0.956 to 1.010 | 1.004 | 0.984 | 0.988 |
| image_sort_overflow | comparable | 108.09 ms (106.43 ms to 117.16 ms) | 107.89 ms (106.85 ms to 111.72 ms) | 1.283 / 0.084 | 1.007 | 0.897 to 1.053 | 0.986 | 0.999 | 0.980 |
| image_sort_next_month | comparable | 171.83 ms (170.03 ms to 172.57 ms) | 170.95 ms (169.07 ms to 174.03 ms) | 0.148 / 0.360 | 0.995 | 0.977 to 1.032 | 1.004 | 0.997 | 1.005 |
| image_window_cast | comparable | 118.58 ms (116.29 ms to 121.79 ms) | 114.74 ms (112.12 ms to 117.08 ms) | 0.940 / 0.075 | 0.968 | 0.890 to 1.095 | 0.971 | 0.985 | 1.002 |
| image_window_id_plus_one | comparable | 97.47 ms (96.92 ms to 98.20 ms) | 98.59 ms (96.65 ms to 101.98 ms) | 0.094 / 0.174 | 1.005 | 0.990 to 1.084 | 1.007 | 1.004 | 0.996 |
| image_window_overflow | comparable | 117.24 ms (116.16 ms to 117.99 ms) | 118.24 ms (116.88 ms to 120.74 ms) | 0.077 / 1.003 | 1.009 | 0.989 to 1.062 | 1.025 | 1.007 | 0.990 |
| image_window_next_month | comparable | 211.07 ms (209.63 ms to 216.55 ms) | 210.33 ms (208.95 ms to 212.06 ms) | 0.789 / 0.113 | 0.994 | 0.952 to 1.007 | 1.002 | 0.989 | 1.018 |
| late_inversion | comparable | 87.68 ms (81.01 ms to 89.97 ms) | 88.79 ms (82.43 ms to 100.58 ms) | 0.146 / 1.446 | 1.012 | 0.902 to 1.250 | 1.017 | 1.004 | 0.998 |
