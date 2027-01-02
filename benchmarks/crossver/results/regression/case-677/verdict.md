# Regression check: pass (`no_regression`)

No calibrated metric is beyond its limit.

- Base `base`: commit `857a7f913a81c3e600a6f9d3e3bf9118bdf0f0b2`, wheel `29cfde60e8477224`
- Candidate `candidate`: commit `da9813d4dce3e24d548b8bbaf50f9f1fcb1744e7`, wheel `e92c1461ec10cfe3`
- Run `e9efcd776e6abd69`, limits from the runs `d7b6dbe7df8b7d54`, `26cd7565c1a2b7ed`, `a496715a26682f36` and the placements placed-32
- 6 metrics enforced. The others are advisory.

A ratio is the median of the block ratios, unless its row says otherwise.

| Lane | Workload | Metric | Ratio | Blocks | Base against itself | Limit | State |
|---|---|---|---|---|---|---|---|
| equivalent | pattern_count | wall | 1.072 | 1.004 to 1.099 | 0.986 | 1.484 | ok |
| equivalent | pattern_count | CPU | 1.083 | 1.056 to 1.100 | 0.983 | 1.379 | ok |
| equivalent | pattern_count | peak RSS | 1.026 | 1.020 to 1.057 | 1.004 | 1.069 | ok |
| equivalent | pattern_count_10k | wall | 0.991 | 0.952 to 1.060 | 1.069 | 1.402 | ok |
| equivalent | pattern_count_10k | CPU | 1.007 | 0.987 to 1.054 | 1.062 | 1.536 | ok |
| equivalent | pattern_count_10k | peak RSS | 1.026 | 1.024 to 1.028 | 0.999 | 1.083 | ok |
