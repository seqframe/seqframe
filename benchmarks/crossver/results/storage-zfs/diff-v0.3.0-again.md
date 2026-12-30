# `v0.3.0` against `v0.3.0-again`

- Base `v0.3.0` (`wheel:seqframe-0.3.0-cp313-abi3-manylinux_2_28_x86_64.whl`): seqframe 0.3.0, commit not recorded, wheel `0a144c40404c6c47`, compiler not recorded; run `fe4d86f47404df18`
  - foundation v1 (`bbfa140b2c327389`): 4 blocks of 5 trials after 2 warm-ups
  - Intel(R) Core(TM) i7-8700K CPU @ 3.70GHz, 4 usable CPUs, Debian GNU/Linux 13 (trixie)
- Candidate `v0.3.0-again` (`wheel:seqframe-0.3.0-cp313-abi3-manylinux_2_28_x86_64.whl`): seqframe 0.3.0, commit not recorded, wheel `0a144c40404c6c47`, compiler not recorded; run `fe4d86f47404df18`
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
| filter_project | comparable | 7.88 ms (7.74 ms to 8.28 ms) | 8.39 ms (7.91 ms to 8.93 ms) | 0.166 / 0.171 | 1.023 | 1.015 to 1.053 | 1.009 | 1.022 | 0.996 |
| group_sum | comparable | 14.78 ms (14.28 ms to 16.06 ms) | 15.38 ms (14.51 ms to 17.13 ms) | 0.086 / 0.097 | 1.067 | 0.957 to 1.166 | 1.033 | 1.064 | 0.996 |
| session_count | comparable | 6.44 ms (6.39 ms to 6.49 ms) | 6.43 ms (6.37 ms to 6.45 ms) | 0.124 / 0.404 | 0.994 | 0.987 to 1.004 | 0.939 | n/a | 0.996 |
| filter_project_10k | comparable | 1.86 ms (1.76 ms to 1.93 ms) | 1.80 ms (1.76 ms to 1.85 ms) | 1.103 / 0.000 | 0.939 | 0.830 to 1.064 | 0.954 | 0.977 | 1.000 |
