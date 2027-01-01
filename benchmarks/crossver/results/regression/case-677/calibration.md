# Noise of `base` over 3 runs

- Build: commit `857a7f913a81c3e600a6f9d3e3bf9118bdf0f0b2`, wheel `29cfde60e8477224`
- Runner: Intel(R) Core(TM) i7-8700K CPU @ 3.70GHz, CPUs [0, 2, 5, 7], Debian GNU/Linux 13 (trixie), Linux 7.0.14-34-pve
- Plan: foundation v1, 4 blocks of 5 trials, 4 partitions
- Builds of the same source with another code placement: 1

The spans are those of the ratios to the base in single blocks. A limit follows from the largest deviation in its row,
in either direction. It is measured noise and not a budget.

| Lane | Workload | Metric | Same build | Other placement | Limit |
|---|---|---|---|---|---|
| equivalent | pattern_count | wall | 0.918 to 1.062 | 1.006 to 1.218 | 1.484 |
| equivalent | pattern_count | CPU | 0.914 to 1.051 | 1.004 to 1.174 | 1.379 |
| equivalent | pattern_count | peak RSS | 0.976 to 1.004 | 0.967 to 0.989 | 1.069 |
| equivalent | pattern_count_10k | wall | 0.973 to 1.101 | 0.908 to 1.184 | 1.402 |
| equivalent | pattern_count_10k | CPU | 0.957 to 1.070 | 0.916 to 1.240 | 1.536 |
| equivalent | pattern_count_10k | peak RSS | 0.999 to 1.006 | 0.961 to 0.964 | 1.083 |

6 limits, from 1.069 to 1.536, median 1.390.
