# `v0.3.0` against `v0.3.0-again`

- Base `v0.3.0` (`wheel:seqframe-0.3.0-cp313-abi3-manylinux_2_28_x86_64.whl`): seqframe 0.3.0, commit not recorded, wheel `0a144c40404c6c47`, compiler not recorded; run `84b136fe9e03c714`
  - foundation v1 (`bbfa140b2c327389`): 4 blocks of 5 trials after 2 warm-ups
  - Intel(R) Core(TM) i7-8700K CPU @ 3.70GHz, 4 usable CPUs, Debian GNU/Linux 13 (trixie)
- Candidate `v0.3.0-again` (`wheel:seqframe-0.3.0-cp313-abi3-manylinux_2_28_x86_64.whl`): seqframe 0.3.0, commit not recorded, wheel `0a144c40404c6c47`, compiler not recorded; run `84b136fe9e03c714`
  - foundation v1 (`bbfa140b2c327389`): 4 blocks of 5 trials after 2 warm-ups
  - Intel(R) Core(TM) i7-8700K CPU @ 3.70GHz, 4 usable CPUs, Debian GNU/Linux 13 (trixie)
- Same build: yes, so every ratio below is noise
- Interleaved: yes
- Data `events-1m`: file `6809fa4b55a13679`
- Data `events-10k`: file `e2c8ae1968dfd048`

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
| filter_project | comparable | 8.08 ms (7.93 ms to 8.43 ms) | 8.44 ms (7.89 ms to 8.78 ms) | 0.058 / 0.125 | 1.050 | 0.935 to 1.119 | 0.974 | 0.966 | 0.998 |
| group_sum | comparable | 14.86 ms (14.42 ms to 16.58 ms) | 15.15 ms (14.41 ms to 15.45 ms) | 0.026 / 0.044 | 0.966 | 0.909 to 1.035 | 1.002 | 0.966 | 1.006 |
| session_count | comparable | 6.28 ms (6.18 ms to 6.37 ms) | 6.28 ms (6.24 ms to 6.32 ms) | 0.315 / 0.085 | 1.005 | 0.949 to 1.022 | 1.015 | n/a | 0.998 |
| filter_project_10k | comparable | 1.69 ms (1.68 ms to 1.73 ms) | 1.70 ms (1.65 ms to 1.73 ms) | 0.619 / 0.450 | 0.993 | 0.976 to 1.012 | 0.989 | 0.978 | 1.000 |
