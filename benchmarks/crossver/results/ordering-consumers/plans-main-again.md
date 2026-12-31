# Plans of `main` against `main-again`

- Base `main`: commit `e9dec2352f6f22a981335aa6863a8d0e08847fb4`, wheel `af4620e617fb76ff`; run `e9d07215b10d06cb`, diagnostics `804f3a2dea4b205e`
- Candidate `main-again`: commit `e9dec2352f6f22a981335aa6863a8d0e08847fb4`, wheel `af4620e617fb76ff`; run `e9d07215b10d06cb`, diagnostics `804f3a2dea4b205e`

Advisory. A changed plan is not a regression, and an unchanged one does not explain a ratio away.

| Lane | Workload | Status | Compared | Changes |
|---|---|---|---|---|
| equivalent | trace_runs_parquet | same plan | execution |  |
| equivalent | trace_totals_parquet | same plan | execution |  |
| equivalent | trace_zone_size_parquet | same plan | execution |  |
| equivalent | trace_runs_memory | same plan | execution |  |
| equivalent | trace_totals_memory | same plan | execution |  |
| equivalent | trace_zone_size_memory | same plan | execution |  |
| equivalent | trace_runs_stream | same plan | execution |  |
| equivalent | trace_totals_stream | same plan | execution |  |
| equivalent | trace_zone_size_stream | same plan | execution |  |
