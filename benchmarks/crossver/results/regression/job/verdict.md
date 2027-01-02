# Regression check: pass (`no_regression`)

No calibrated metric is beyond its limit.

- Base `base`: commit `8bf664543477d4d71a5a36ee6b3bcbd33c76381f`, wheel `b0e58e9c0481e588`
- Candidate `candidate`: commit `e9dec2352f6f22a981335aa6863a8d0e08847fb4`, wheel `af4620e617fb76ff`
- Run `37c686f3d2bea096`, limits from the runs `4f2bf05071981e99`, `58de6f4900ae20a4`, `c3df4015cf94c106` and the placements placed-32, placed-64
- 36 metrics enforced. The others are advisory.

A ratio is the median of the block ratios, unless its row says otherwise.

| Lane | Workload | Metric | Ratio | Blocks | Base against itself | Limit | State |
|---|---|---|---|---|---|---|---|
| equivalent | filter_project | wall | 0.983 | 0.916 to 1.088 | 0.984 | 1.562 | ok |
| equivalent | filter_project | CPU | 1.025 | 0.950 to 1.073 | 1.011 | 1.332 | ok |
| equivalent | filter_project | peak RSS | 1.000 | 0.988 to 1.005 | 0.987 | 1.139 | ok |
| equivalent | window_lag | wall | 0.996 | 0.983 to 1.025 | 1.000 | 1.261 | ok |
| equivalent | window_lag | CPU | 0.993 | 0.972 to 1.022 | 0.996 | 1.212 | ok |
| equivalent | window_lag | peak RSS | 1.000 | 0.975 to 1.014 | 0.999 | 1.094 | ok |
| equivalent | group_sum | wall | 1.045 | 0.907 to 1.083 | 0.974 | 1.450 | ok |
| equivalent | group_sum | CPU | 1.002 | 0.994 to 1.039 | 1.043 | 1.181 | ok |
| equivalent | group_sum | peak RSS | 1.006 | 0.978 to 1.009 | 1.003 | 1.099 | ok |
| equivalent | sort_tail | wall | 0.927 | 0.905 to 1.039 | 0.970 | 1.250 | ok |
| equivalent | sort_tail | CPU | 0.946 | 0.943 to 1.020 | 0.973 | 1.168 | ok |
| equivalent | sort_tail | peak RSS | 1.017 | 0.989 to 1.208 | 1.049 | 1.441 | ok |
| equivalent | session_count | wall | 1.005 | 0.708 to 1.015 | 1.004 | 1.062 | ok |
| equivalent | session_count | CPU | 0.991 | 0.791 to 1.018 | 0.967 | 1.274 | ok |
| equivalent | session_count | peak RSS | 0.998 | 0.996 to 1.001 | 1.002 | 1.064 | ok |
| equivalent | pattern_count | wall | 0.985 | 0.966 to 1.006 | 0.987 | 1.240 | ok |
| equivalent | pattern_count | CPU | 0.993 | 0.982 to 1.009 | 0.997 | 1.367 | ok |
| equivalent | pattern_count | peak RSS | 0.999 | 0.997 to 1.001 | 0.998 | 1.058 | ok |
| equivalent | filter_project_10k | wall | 0.979 | 0.890 to 1.027 | 0.934 | 1.249 | ok |
| equivalent | filter_project_10k | CPU | 0.958 | 0.955 to 1.006 | 0.963 | 1.196 | ok |
| equivalent | filter_project_10k | peak RSS | 1.002 | 0.998 to 1.003 | 1.001 | 1.073 | ok |
| equivalent | window_lag_10k | wall | 1.000 | 0.913 to 1.075 | 1.012 | 1.158 | ok |
| equivalent | window_lag_10k | CPU | 1.002 | 0.982 to 1.081 | 1.014 | 1.194 | ok |
| equivalent | window_lag_10k | peak RSS | 0.999 | 0.996 to 1.001 | 1.001 | 1.078 | ok |
| equivalent | group_sum_10k | wall | 0.975 | 0.938 to 0.999 | 1.004 | 1.361 | ok |
| equivalent | group_sum_10k | CPU | 0.987 | 0.902 to 1.071 | 1.006 | 1.523 | ok |
| equivalent | group_sum_10k | peak RSS | 1.000 | 0.988 to 1.006 | 1.000 | 1.084 | ok |
| equivalent | sort_tail_10k | wall | 0.963 | 0.902 to 1.072 | 0.969 | 1.213 | ok |
| equivalent | sort_tail_10k | CPU | 0.930 | 0.835 to 1.106 | 0.953 | 1.339 | ok |
| equivalent | sort_tail_10k | peak RSS | 0.999 | 0.995 to 1.004 | 1.001 | 1.086 | ok |
| equivalent | session_count_10k | wall | 0.990 | 0.980 to 1.058 | 0.986 | 1.504 | ok |
| equivalent | session_count_10k | CPU | 0.974 | 0.888 to 1.041 | 1.037 | 1.710 | ok |
| equivalent | session_count_10k | peak RSS | 0.999 | 0.998 to 1.003 | 0.999 | 1.067 | ok |
| equivalent | pattern_count_10k | wall | 1.036 | 1.024 to 1.204 | 1.016 | 1.805 | ok |
| equivalent | pattern_count_10k | CPU | 1.026 | 0.956 to 1.175 | 0.991 | 1.628 | ok |
| equivalent | pattern_count_10k | peak RSS | 1.001 | 0.997 to 1.003 | 1.001 | 1.072 | ok |

## Plans (advisory)

What the plans differ in decided nothing above.

- No plan differs.
