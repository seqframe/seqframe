# Plans of `main` against `main-again`

- Base `main`: commit `e9dec2352f6f22a981335aa6863a8d0e08847fb4`, wheel `af4620e617fb76ff`; run `87b591b82112ef92`, diagnostics `7ca93824a0df2fe3`
- Candidate `main-again`: commit `e9dec2352f6f22a981335aa6863a8d0e08847fb4`, wheel `af4620e617fb76ff`; run `87b591b82112ef92`, diagnostics `7ca93824a0df2fe3`

Advisory. A changed plan is not a regression, and an unchanged one does not explain a ratio away.

| Lane | Workload | Status | Compared | Changes |
|---|---|---|---|---|
| equivalent | trace_lag_parquet | same plan | execution |  |
| equivalent | trace_runs_parquet | same plan | execution |  |
| equivalent | trace_totals_parquet | same plan | execution |  |
| equivalent | trace_lag_memory | same plan | execution |  |
| equivalent | trace_runs_memory | same plan | execution |  |
| equivalent | trace_totals_memory | same plan | execution |  |
| equivalent | trace_lag_stream | same plan | execution |  |
| equivalent | trace_runs_stream | same plan | execution |  |
| equivalent | trace_totals_stream | same plan | execution |  |
