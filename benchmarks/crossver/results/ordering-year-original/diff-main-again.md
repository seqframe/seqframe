# `main` against `main-again`

- Base `main` (`commit:e9dec2352f6f22a981335aa6863a8d0e08847fb4`): seqframe 0.3.0, commit `e9dec2352f6f22a981335aa6863a8d0e08847fb4`, wheel `af4620e617fb76ff`, rustc 1.99.1 (58cf8f9c3 2026-10-13); run `0281075d7fc659ac`
  - ordering v1 (`65fee4d3bcc9a157`): 3 blocks of 2 trials after 1 warm-ups
  - Intel(R) Core(TM) i7-8700K CPU @ 3.70GHz, 4 usable CPUs, Debian GNU/Linux 13 (trixie)
- Candidate `main-again` (`commit:e9dec2352f6f22a981335aa6863a8d0e08847fb4`): seqframe 0.3.0, commit `e9dec2352f6f22a981335aa6863a8d0e08847fb4`, wheel `af4620e617fb76ff`, rustc 1.99.1 (58cf8f9c3 2026-10-13); run `0281075d7fc659ac`
  - ordering v1 (`65fee4d3bcc9a157`): 3 blocks of 2 trials after 1 warm-ups
  - Intel(R) Core(TM) i7-8700K CPU @ 3.70GHz, 4 usable CPUs, Debian GNU/Linux 13 (trixie)
- Same build: yes, so every ratio below is noise
- Interleaved: yes
- Data `taxi-2025-original`: file `19e85680df6bfe93`, nyc_tlc_yellow_2025 v0.2.0, large/original; catalog commit `25fb468bf3ab`, manifest `232a0d3035dac88f`, which states the sources `9af277e4c0d3f9de`, `037cba555a73663f`, `20c4b77cce457b7c`, `6f98938de9380a3f`, `7ef46bcd0fceee7f`, `1bea7f5b09c74441`, `1efa6a0458dc6034`, `b982ace703e3564d`, `cd39b9901f01d1fd`, `e1f63caf331bc623`, `2cf2f3127f96d4d5`, `eaba7ff61ebb6453`

Wall times show the median and 25th to 75th percentiles across trials.
Ratios are medians of within-block ratios of medians (candidate/base). The range covers wall ratios.
Other CPU shows the maximum cores used by other processes per side. Treat busy runs with caution.
Only validated answers to the same question get ratios. No threshold is applied.

## Equivalent contracts

Ratios require the same contract and pinned engine layout.

- Base layout: target_partitions 4, batch_size 8192
- Candidate layout: target_partitions 4, batch_size 8192

| Workload | Status | Base wall | Candidate wall | Other CPU (base / candidate) | Wall ratio | Block range | CPU ratio | First output ratio | Peak RSS ratio |
|---|---|---|---|---|---|---|---|---|---|
| arm_original_2025 | comparable | 12.463 s (12.346 s to 12.503 s) | 12.684 s (12.541 s to 12.821 s) | 0.073 / 0.071 | 1.023 | 1.005 to 1.025 | 1.018 | 1.023 | 0.997 |
