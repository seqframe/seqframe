# Plans of `main` against `main-again`

- Base `main`: commit `e9dec2352f6f22a981335aa6863a8d0e08847fb4`, wheel `af4620e617fb76ff`; run `af99d57005d86f3a`, diagnostics `0efe8438e46f084d`
- Candidate `main-again`: commit `e9dec2352f6f22a981335aa6863a8d0e08847fb4`, wheel `af4620e617fb76ff`; run `af99d57005d86f3a`, diagnostics `0efe8438e46f084d`

Advisory. A changed plan is not a regression, and an unchanged one does not explain a ratio away.

| Lane | Workload | Status | Compared | Changes |
|---|---|---|---|---|
| equivalent | trace_zone_size_memory | same plan | execution |  |
| equivalent | ties_filter_stream | unavailable |  |  |
| equivalent | opposite_order | same plan | execution |  |
| equivalent | files_overlapping_sort | same plan | execution |  |

- equivalent `ties_filter_stream`: base: the run has no timing to explain: it is wrong_result
- equivalent `ties_filter_stream`: base: column total_amount, row 727483: 56.65, expected -56.65
- equivalent `ties_filter_stream`: candidate: the run has no timing to explain: it is wrong_result
- equivalent `ties_filter_stream`: candidate: column total_amount, row 727483: 56.65, expected -56.65
