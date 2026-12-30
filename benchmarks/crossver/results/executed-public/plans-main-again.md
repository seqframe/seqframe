# Plans of `main` against `main-again`

- Base `main`: commit `857a7f913a81c3e600a6f9d3e3bf9118bdf0f0b2`, wheel `35b5c04252e1376b`; run `d6b71c9ae7a7d254`, diagnostics `ed40b73aec9116bb`
- Candidate `main-again`: commit `857a7f913a81c3e600a6f9d3e3bf9118bdf0f0b2`, wheel `35b5c04252e1376b`; run `d6b71c9ae7a7d254`, diagnostics `ed40b73aec9116bb`

Advisory. A changed plan is not a regression, and an unchanged one does not explain a ratio away.

| Lane | Workload | Status | Compared | Changes |
|---|---|---|---|---|
| equivalent | long_trips_small | same plan | text |  |
| equivalent | zone_totals_small | same plan | text |  |
| equivalent | zone_runs_small | unavailable |  |  |
| equivalent | long_trips_large | same plan | text |  |
| equivalent | zone_totals_large | same plan | text |  |
| equivalent | zone_runs_large | unavailable |  |  |
| defaults | long_trips_small | same plan | text |  |
| defaults | zone_totals_small | same plan | text |  |
| defaults | zone_runs_small | unavailable |  |  |
| defaults | long_trips_large | same plan | text |  |
| defaults | zone_totals_large | same plan | text |  |
| defaults | zone_runs_large | unavailable |  |  |

- equivalent `long_trips_small`, equivalent `zone_totals_small`, equivalent `long_trips_large`, equivalent `zone_totals_large`, defaults `long_trips_small`, defaults `zone_totals_small`, defaults `long_trips_large`, defaults `zone_totals_large`: only the text of the plans was compared: a build cannot say what it executed
- equivalent `zone_runs_small`, equivalent `zone_runs_large`, defaults `zone_runs_small`, defaults `zone_runs_large`: base: a scalar plans and runs inside its call, and the build has no execution capture
- equivalent `zone_runs_small`, equivalent `zone_runs_large`, defaults `zone_runs_small`, defaults `zone_runs_large`: candidate: a scalar plans and runs inside its call, and the build has no execution capture
