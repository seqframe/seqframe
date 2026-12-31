# Plans of `main` against `main-again`

- Base `main`: commit `e9dec2352f6f22a981335aa6863a8d0e08847fb4`, wheel `af4620e617fb76ff`; run `176dbda39735c8bf`, diagnostics `93d8fd5828fa6dd9`
- Candidate `main-again`: commit `e9dec2352f6f22a981335aa6863a8d0e08847fb4`, wheel `af4620e617fb76ff`; run `176dbda39735c8bf`, diagnostics `93d8fd5828fa6dd9`

Advisory. A changed plan is not a regression, and an unchanged one does not explain a ratio away.

| Lane | Workload | Status | Compared | Changes |
|---|---|---|---|---|
| equivalent | events_lag_parquet | same plan | execution |  |
| equivalent | events_runs_parquet | same plan | execution |  |
| equivalent | events_match_rows_parquet | same plan | execution |  |
| equivalent | events_match_count_parquet | same plan | execution |  |
| equivalent | events_lag_memory | same plan | execution |  |
| equivalent | events_runs_memory | same plan | execution |  |
| equivalent | events_match_rows_memory | same plan | execution |  |
| equivalent | events_match_count_memory | same plan | execution |  |
| equivalent | events_lag_stream | same plan | execution |  |
| equivalent | events_runs_stream | same plan | execution |  |
| equivalent | events_match_rows_stream | same plan | execution |  |
| equivalent | events_match_count_stream | same plan | execution |  |
