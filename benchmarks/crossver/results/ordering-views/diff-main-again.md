# `main` against `main-again`

- Base `main` (`commit:e9dec2352f6f22a981335aa6863a8d0e08847fb4`): seqframe 0.3.0, commit `e9dec2352f6f22a981335aa6863a8d0e08847fb4`, wheel `af4620e617fb76ff`, rustc 1.99.1 (58cf8f9c3 2026-10-13); run `e4001bce7fdc8f85`
  - ordering v1 (`65fee4d3bcc9a157`): 3 blocks of 2 trials after 1 warm-ups
  - Intel(R) Core(TM) i7-8700K CPU @ 3.70GHz, 4 usable CPUs, Debian GNU/Linux 13 (trixie)
- Candidate `main-again` (`commit:e9dec2352f6f22a981335aa6863a8d0e08847fb4`): seqframe 0.3.0, commit `e9dec2352f6f22a981335aa6863a8d0e08847fb4`, wheel `af4620e617fb76ff`, rustc 1.99.1 (58cf8f9c3 2026-10-13); run `e4001bce7fdc8f85`
  - ordering v1 (`65fee4d3bcc9a157`): 3 blocks of 2 trials after 1 warm-ups
  - Intel(R) Core(TM) i7-8700K CPU @ 3.70GHz, 4 usable CPUs, Debian GNU/Linux 13 (trixie)
- Same build: yes, so every ratio below is noise
- Interleaved: yes
- Data `wikimedia-original`: file `baf1acfca52c07e5`, wikimedia_pageviews_2024_01_6h v0.2.0, large/original; catalog commit `25fb468bf3ab`, manifest `be1489b5766a2495`, which states the sources `c0e28485f8b05c6b`, `2a8debc61e70cc1a`, `16645a94ad518f2e`, `5c19b703d2656637`, `c8ce5ba028a0a20c`, `c2dda822b85a6211`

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
| titles_alone | comparable | 2.758 s (2.717 s to 3.034 s) | 2.767 s (2.723 s to 3.023 s) | 0.113 / 0.116 | 0.999 | 0.985 to 1.013 | 1.003 | 1.013 | 1.007 |
| titles_top | comparable | 8.480 s (8.161 s to 8.734 s) | 9.089 s (8.496 s to 9.543 s) | 0.181 / 0.152 | 1.049 | 1.023 to 1.101 | 1.049 | 1.049 | 1.073 |
| titles_collect_top | comparable | 2.956 s (2.921 s to 3.218 s) | 3.030 s (2.912 s to 3.146 s) | 0.330 / 0.453 | 0.996 | 0.935 to 1.102 | 0.999 | 0.996 | 0.983 |
| domains_alone | comparable | 186.14 ms (176.25 ms to 192.40 ms) | 195.60 ms (176.92 ms to 204.69 ms) | 0.054 / 0.361 | 1.059 | 0.988 to 1.067 | 1.037 | 1.059 | 1.008 |
| domains_top | comparable | 634.60 ms (611.02 ms to 703.12 ms) | 612.32 ms (609.98 ms to 630.85 ms) | 0.161 / 1.952 | 0.964 | 0.903 to 0.997 | 0.967 | 0.964 | 1.009 |
| domains_collect_top | comparable | 207.87 ms (181.02 ms to 243.46 ms) | 211.38 ms (180.15 ms to 213.11 ms) | 0.081 / 0.121 | 0.987 | 0.789 to 1.017 | 0.971 | 0.987 | 1.004 |
| titles_tied_top | comparable | 8.796 s (8.269 s to 9.955 s) | 9.679 s (9.618 s to 9.935 s) | 0.342 / 0.113 | 1.115 | 1.037 to 1.141 | 1.119 | 1.115 | 0.987 |
