# Plans of `main` against `branch`

- Base `main`: commit `857a7f913a81c3e600a6f9d3e3bf9118bdf0f0b2`, wheel `35b5c04252e1376b`; run `6612ae6bcbc0c964`, diagnostics `4dc79d622bc48fbf`
- Candidate `branch`: commit `da9813d4dce3e24d548b8bbaf50f9f1fcb1744e7`, wheel `4126787f93556aec`; run `6612ae6bcbc0c964`, diagnostics `4dc79d622bc48fbf`

Advisory. A changed plan is not a regression, and an unchanged one does not explain a ratio away.

| Lane | Workload | Status | Compared | Changes |
|---|---|---|---|---|
| equivalent | filter_project | same plan | text |  |
| equivalent | window_lag | same plan | text |  |
| equivalent | group_sum | same plan | text |  |
| equivalent | sort_tail | same plan | text |  |
| equivalent | session_count | unavailable |  |  |
| equivalent | pattern_count | unavailable |  |  |
| equivalent | filter_project_10k | same plan | text |  |
| equivalent | window_lag_10k | same plan | text |  |
| equivalent | group_sum_10k | same plan | text |  |
| equivalent | sort_tail_10k | same plan | text |  |
| equivalent | session_count_10k | unavailable |  |  |
| equivalent | pattern_count_10k | unavailable |  |  |
| defaults | filter_project | same plan | text |  |
| defaults | window_lag | same plan | text |  |
| defaults | group_sum | same plan | text |  |
| defaults | sort_tail | same plan | text |  |
| defaults | session_count | unavailable |  |  |
| defaults | pattern_count | unavailable |  |  |
| defaults | filter_project_10k | same plan | text |  |
| defaults | window_lag_10k | same plan | text |  |
| defaults | group_sum_10k | same plan | text |  |
| defaults | sort_tail_10k | same plan | text |  |
| defaults | session_count_10k | unavailable |  |  |
| defaults | pattern_count_10k | unavailable |  |  |

- equivalent `filter_project`, equivalent `window_lag`, equivalent `group_sum`, equivalent `sort_tail`, equivalent `filter_project_10k`, equivalent `window_lag_10k`, equivalent `group_sum_10k`, equivalent `sort_tail_10k`, defaults `filter_project`, defaults `window_lag`, defaults `group_sum`, defaults `sort_tail`, defaults `filter_project_10k`, defaults `window_lag_10k`, defaults `group_sum_10k`, defaults `sort_tail_10k`: only the text of the plans was compared: a build cannot say what it executed
- equivalent `session_count`, equivalent `pattern_count`, equivalent `session_count_10k`, equivalent `pattern_count_10k`, defaults `session_count`, defaults `pattern_count`, defaults `session_count_10k`, defaults `pattern_count_10k`: base: a scalar plans and runs inside its call, and the build has no execution capture
