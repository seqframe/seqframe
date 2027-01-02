# Controls

| Control | Exit | Verdict | Reason | As expected |
|---|---|---|---|---|
| clean | 0 | pass | `no_regression` | yes |
| slow | 1 | fail | `performance_regression` | yes |
| memory | 1 | fail | `performance_regression` | yes |
| plan | 0 | pass | `no_regression` | yes |
| wrong | 1 | fail | `correctness_failure` | yes |
| dependencies | 1 | fail | `infra_failure` | yes |
| missing-run | 2 | invalid | `unreadable_input` | yes |
| truncated-run | 2 | invalid | `unreadable_input` | yes |
| missing-calibration | 2 | invalid | `unreadable_input` | yes |
| truncated-calibration | 2 | invalid | `unreadable_input` | yes |
| incomplete-calibration | 2 | invalid | `unreadable_input` | yes |
| incomplete-run | 1 | fail | `unvalidated_workload` | yes |
| incompatible-run | 1 | invalid | `incompatible_inputs` | yes |
| other-answer | 1 | invalid | `incompatible_inputs` | yes |
| unmeasured-blocks | 1 | fail | `missing_metrics` | yes |
| uncalibrated | 0 | advisory | `advisory_only` | yes |
