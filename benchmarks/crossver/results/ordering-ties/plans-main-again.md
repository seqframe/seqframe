# Plans of `main` against `main-again`

- Base `main`: commit `e9dec2352f6f22a981335aa6863a8d0e08847fb4`, wheel `af4620e617fb76ff`; run `9393b52f68bdca6c`, diagnostics `13b7b7862d769e4d`
- Candidate `main-again`: commit `e9dec2352f6f22a981335aa6863a8d0e08847fb4`, wheel `af4620e617fb76ff`; run `9393b52f68bdca6c`, diagnostics `13b7b7862d769e4d`

Advisory. A changed plan is not a regression, and an unchanged one does not explain a ratio away.

| Lane | Workload | Status | Compared | Changes |
|---|---|---|---|---|
| equivalent | ties_declared_parquet | same plan | execution |  |
| equivalent | ties_filter_parquet | same plan | execution |  |
| equivalent | ties_declared_memory | same plan | execution |  |
| equivalent | ties_filter_memory | same plan | execution |  |
| equivalent | ties_declared_stream | same plan | execution |  |
| equivalent | ties_filter_stream | same plan | execution |  |
