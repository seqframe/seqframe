# Noise of `base` over 3 runs

- Build: commit `8bf664543477d4d71a5a36ee6b3bcbd33c76381f`, wheel `b0e58e9c0481e588`
- Runner: Intel(R) Core(TM) i7-8700K CPU @ 3.70GHz, CPUs [0, 2, 5, 7], Debian GNU/Linux 13 (trixie), Linux 7.0.14-34-pve
- Plan: foundation v1, 4 blocks of 5 trials, 4 partitions
- Builds of the same source with another code placement: 2

The spans are those of the ratios to the base in single blocks. A limit follows from the largest deviation in its row,
in either direction. It is measured noise and not a budget.

| Lane | Workload | Metric | Same build | Other placement | Limit |
|---|---|---|---|---|---|
| equivalent | filter_project | wall | 0.930 to 1.208 | 0.864 to 1.250 | 1.562 |
| equivalent | filter_project | CPU | 0.907 to 1.098 | 0.907 to 1.154 | 1.332 |
| equivalent | filter_project | peak RSS | 0.968 to 1.025 | 0.937 to 1.004 | 1.139 |
| equivalent | window_lag | wall | 0.989 to 1.123 | 0.959 to 1.035 | 1.261 |
| equivalent | window_lag | CPU | 0.992 to 1.101 | 0.962 to 1.027 | 1.212 |
| equivalent | window_lag | peak RSS | 0.973 to 1.020 | 0.956 to 1.010 | 1.094 |
| equivalent | group_sum | wall | 0.910 to 1.168 | 0.831 to 1.200 | 1.450 |
| equivalent | group_sum | CPU | 0.983 to 1.087 | 0.935 to 1.086 | 1.181 |
| equivalent | group_sum | peak RSS | 0.975 to 1.009 | 0.954 to 0.995 | 1.099 |
| equivalent | sort_tail | wall | 0.917 to 1.061 | 0.932 to 1.118 | 1.250 |
| equivalent | sort_tail | CPU | 0.934 to 1.038 | 0.961 to 1.081 | 1.168 |
| equivalent | sort_tail | peak RSS | 0.875 to 1.200 | 0.865 to 1.195 | 1.441 |
| equivalent | session_count | wall | 0.980 to 1.026 | 0.971 to 1.024 | 1.062 |
| equivalent | session_count | CPU | 0.968 to 1.022 | 0.886 to 1.016 | 1.274 |
| equivalent | session_count | peak RSS | 0.996 to 1.008 | 0.969 to 0.981 | 1.064 |
| equivalent | pattern_count | wall | 0.970 to 1.022 | 0.905 to 1.113 | 1.240 |
| equivalent | pattern_count | CPU | 0.961 to 1.042 | 0.930 to 1.169 | 1.367 |
| equivalent | pattern_count | peak RSS | 0.997 to 1.003 | 0.972 to 0.981 | 1.058 |
| equivalent | filter_project_10k | wall | 0.912 to 1.117 | 0.898 to 1.112 | 1.249 |
| equivalent | filter_project_10k | CPU | 0.927 to 1.094 | 0.921 to 1.091 | 1.196 |
| equivalent | filter_project_10k | peak RSS | 0.998 to 1.003 | 0.965 to 0.972 | 1.073 |
| equivalent | window_lag_10k | wall | 0.971 to 1.076 | 0.973 to 1.075 | 1.158 |
| equivalent | window_lag_10k | CPU | 0.973 to 1.093 | 0.943 to 1.064 | 1.194 |
| equivalent | window_lag_10k | peak RSS | 0.996 to 1.004 | 0.963 to 0.970 | 1.078 |
| equivalent | group_sum_10k | wall | 0.871 to 1.108 | 0.858 to 1.166 | 1.361 |
| equivalent | group_sum_10k | CPU | 0.855 to 1.152 | 0.817 to 1.234 | 1.523 |
| equivalent | group_sum_10k | peak RSS | 0.990 to 1.007 | 0.961 to 0.977 | 1.084 |
| equivalent | sort_tail_10k | wall | 0.908 to 1.065 | 0.913 to 1.078 | 1.213 |
| equivalent | sort_tail_10k | CPU | 0.864 to 1.041 | 0.866 to 1.101 | 1.339 |
| equivalent | sort_tail_10k | peak RSS | 0.990 to 1.005 | 0.960 to 0.974 | 1.086 |
| equivalent | session_count_10k | wall | 0.870 to 1.147 | 0.815 to 1.211 | 1.504 |
| equivalent | session_count_10k | CPU | 0.828 to 1.234 | 0.879 to 1.308 | 1.710 |
| equivalent | session_count_10k | peak RSS | 0.996 to 1.003 | 0.968 to 0.975 | 1.067 |
| equivalent | pattern_count_10k | wall | 0.888 to 1.101 | 0.867 to 1.344 | 1.805 |
| equivalent | pattern_count_10k | CPU | 0.866 to 1.091 | 0.882 to 1.276 | 1.628 |
| equivalent | pattern_count_10k | peak RSS | 0.997 to 1.005 | 0.966 to 0.974 | 1.072 |

36 limits, from 1.058 to 1.805, median 1.213.
