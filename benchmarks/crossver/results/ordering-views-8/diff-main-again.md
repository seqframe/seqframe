# `main` against `main-again`

- Base `main` (`commit:e9dec2352f6f22a981335aa6863a8d0e08847fb4`): seqframe 0.3.0, commit `e9dec2352f6f22a981335aa6863a8d0e08847fb4`, wheel `af4620e617fb76ff`, rustc 1.99.1 (58cf8f9c3 2026-10-13); run `37925caadfdc6d72`
  - ordering v1 (`65fee4d3bcc9a157`): 3 blocks of 2 trials after 1 warm-ups
  - Intel(R) Core(TM) i7-8700K CPU @ 3.70GHz, 4 usable CPUs, Debian GNU/Linux 13 (trixie)
- Candidate `main-again` (`commit:e9dec2352f6f22a981335aa6863a8d0e08847fb4`): seqframe 0.3.0, commit `e9dec2352f6f22a981335aa6863a8d0e08847fb4`, wheel `af4620e617fb76ff`, rustc 1.99.1 (58cf8f9c3 2026-10-13); run `37925caadfdc6d72`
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

- Base layout: target_partitions 8, batch_size 8192
- Candidate layout: target_partitions 8, batch_size 8192

| Workload | Status | Base wall | Candidate wall | Other CPU (base / candidate) | Wall ratio | Block range | CPU ratio | First output ratio | Peak RSS ratio |
|---|---|---|---|---|---|---|---|---|---|
| titles_alone | comparable | 2.581 s (2.563 s to 2.621 s) | 2.626 s (2.578 s to 2.649 s) | 0.178 / 0.301 | 1.008 | 1.007 to 1.021 | 1.007 | 1.008 | 0.978 |
| titles_top | comparable | 8.094 s (8.083 s to 8.104 s) | 8.204 s (8.142 s to 8.312 s) | 0.119 / 0.208 | 1.008 | 1.007 to 1.030 | 1.008 | 1.008 | 1.010 |
| titles_collect_top | comparable | 2.599 s (2.574 s to 2.624 s) | 2.596 s (2.566 s to 2.646 s) | 0.222 / 0.282 | 1.001 | 0.988 to 1.016 | 1.000 | 1.001 | 0.992 |
| domains_alone | comparable | 168.27 ms (166.32 ms to 171.63 ms) | 185.54 ms (171.53 ms to 189.25 ms) | 0.188 / 0.113 | 1.056 | 1.016 to 1.128 | 0.991 | 1.056 | 1.000 |
| domains_top | comparable | 613.92 ms (610.47 ms to 616.79 ms) | 612.95 ms (610.03 ms to 620.10 ms) | 0.157 / 0.086 | 1.003 | 0.993 to 1.023 | 1.002 | 1.003 | 1.000 |
| domains_collect_top | comparable | 174.48 ms (172.43 ms to 175.75 ms) | 174.75 ms (171.17 ms to 178.21 ms) | 0.148 / 0.071 | 1.000 | 0.995 to 1.033 | 1.003 | 1.000 | 1.007 |
| titles_tied_top | comparable | 8.387 s (8.184 s to 8.591 s) | 8.162 s (8.111 s to 8.232 s) | 0.659 / 0.139 | 0.987 | 0.904 to 0.993 | 0.986 | 0.987 | 1.037 |
