# Plans of `main` against `main-again`

- Base `main`: commit `e9dec2352f6f22a981335aa6863a8d0e08847fb4`, wheel `af4620e617fb76ff`; run `ca0b18a18e07fa44`, diagnostics `186fb887cce40b60`
- Candidate `main-again`: commit `e9dec2352f6f22a981335aa6863a8d0e08847fb4`, wheel `af4620e617fb76ff`; run `ca0b18a18e07fa44`, diagnostics `186fb887cce40b60`

Advisory. A changed plan is not a regression, and an unchanged one does not explain a ratio away.

| Lane | Workload | Status | Compared | Changes |
|---|---|---|---|---|
| equivalent | trace_lag_parquet | same plan | execution |  |
| equivalent | trace_filter_lag_parquet | same plan | execution |  |
| equivalent | trace_derive_lag_parquet | same plan | execution |  |
| equivalent | trace_lag_memory | same plan | execution |  |
| equivalent | trace_filter_lag_memory | same plan | execution |  |
| equivalent | trace_derive_lag_memory | same plan | execution |  |
| equivalent | trace_lag_stream | same plan | execution |  |
| equivalent | trace_filter_lag_stream | same plan | execution |  |
| equivalent | trace_derive_lag_stream | same plan | execution |  |
