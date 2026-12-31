# Plans of `main` against `main-again`

- Base `main`: commit `e9dec2352f6f22a981335aa6863a8d0e08847fb4`, wheel `af4620e617fb76ff`; run `a4cff24b3bf022eb`, diagnostics `af268a24ccb07295`
- Candidate `main-again`: commit `e9dec2352f6f22a981335aa6863a8d0e08847fb4`, wheel `af4620e617fb76ff`; run `a4cff24b3bf022eb`, diagnostics `af268a24ccb07295`

Advisory. A changed plan is not a regression, and an unchanged one does not explain a ratio away.

| Lane | Workload | Status | Compared | Changes |
|---|---|---|---|---|
| equivalent | trace_select_lag_parquet | same plan | execution |  |
| equivalent | trace_alias_lag_parquet | same plan | execution |  |
| equivalent | trace_resort_lag_parquet | same plan | execution |  |
| equivalent | trace_terminal_parquet | same plan | execution |  |
| equivalent | trace_select_lag_memory | same plan | execution |  |
| equivalent | trace_alias_lag_memory | same plan | execution |  |
| equivalent | trace_resort_lag_memory | same plan | execution |  |
| equivalent | trace_terminal_memory | same plan | execution |  |
| equivalent | trace_select_lag_stream | same plan | execution |  |
| equivalent | trace_alias_lag_stream | same plan | execution |  |
| equivalent | trace_resort_lag_stream | same plan | execution |  |
| equivalent | trace_terminal_stream | same plan | execution |  |
