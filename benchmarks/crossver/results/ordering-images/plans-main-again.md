# Plans of `main` against `main-again`

- Base `main`: commit `e9dec2352f6f22a981335aa6863a8d0e08847fb4`, wheel `af4620e617fb76ff`; run `ae2837247fbd6edb`, diagnostics `710737d82c01162b`
- Candidate `main-again`: commit `e9dec2352f6f22a981335aa6863a8d0e08847fb4`, wheel `af4620e617fb76ff`; run `ae2837247fbd6edb`, diagnostics `710737d82c01162b`

Advisory. A changed plan is not a regression, and an unchanged one does not explain a ratio away.

| Lane | Workload | Status | Compared | Changes |
|---|---|---|---|---|
| equivalent | image_sort_id_plus_one | same plan | execution |  |
| equivalent | image_sort_alias | same plan | execution |  |
| equivalent | image_sort_minute_utc | same plan | execution |  |
| equivalent | image_sort_minute_local | same plan | execution |  |
| equivalent | image_sort_overflow | same plan | execution |  |
| equivalent | image_sort_next_month | same plan | execution |  |
| equivalent | image_window_cast | same plan | execution |  |
| equivalent | image_window_id_plus_one | same plan | execution |  |
| equivalent | image_window_overflow | same plan | execution |  |
| equivalent | image_window_next_month | same plan | execution |  |
| equivalent | late_inversion | same plan | execution |  |
