# `v0.3.0` against `v0.3.0-again`

- Base `v0.3.0` (`wheel:seqframe-0.3.0-cp313-abi3-manylinux_2_28_x86_64.whl`): seqframe 0.3.0, commit not recorded, wheel `0a144c40404c6c47`, compiler not recorded; run `7a7e80c1f9045718`
  - foundation v1 (`bbfa140b2c327389`): 4 blocks of 5 trials after 2 warm-ups
  - Intel(R) Core(TM) i7-8700K CPU @ 3.70GHz, 4 usable CPUs, Debian GNU/Linux 13 (trixie)
- Candidate `v0.3.0-again` (`wheel:seqframe-0.3.0-cp313-abi3-manylinux_2_28_x86_64.whl`): seqframe 0.3.0, commit not recorded, wheel `0a144c40404c6c47`, compiler not recorded; run `7a7e80c1f9045718`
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
| filter_project | comparable | 8.26 ms (7.87 ms to 8.95 ms) | 8.31 ms (8.00 ms to 8.72 ms) | 0.073 / 0.056 | 1.043 | 0.785 to 1.087 | 0.993 | 0.990 | 1.016 |
| group_sum | comparable | 16.01 ms (14.74 ms to 17.51 ms) | 15.33 ms (14.50 ms to 16.02 ms) | 0.169 / 0.163 | 0.982 | 0.864 to 1.023 | 0.992 | 0.982 | 1.004 |
| session_count | comparable | 6.39 ms (6.37 ms to 6.45 ms) | 6.38 ms (6.29 ms to 6.49 ms) | 0.230 / 0.201 | 0.995 | 0.987 to 1.007 | 1.002 | n/a | 0.998 |
| filter_project_10k | comparable | 1.78 ms (1.76 ms to 1.83 ms) | 1.79 ms (1.74 ms to 2.00 ms) | 0.010 / 0.337 | 1.001 | 0.973 to 1.344 | 1.009 | 1.013 | 1.006 |
