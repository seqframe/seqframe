# `main` against `main-again`

- Base `main` (`commit:e9dec2352f6f22a981335aa6863a8d0e08847fb4`): seqframe 0.3.0, commit `e9dec2352f6f22a981335aa6863a8d0e08847fb4`, wheel `af4620e617fb76ff`, rustc 1.99.1 (58cf8f9c3 2026-10-13); run `4e15d583c7e06915`
  - ordering v1 (`65fee4d3bcc9a157`): 3 blocks of 2 trials after 1 warm-ups
  - Intel(R) Core(TM) i7-8700K CPU @ 3.70GHz, 4 usable CPUs, Debian GNU/Linux 13 (trixie)
- Candidate `main-again` (`commit:e9dec2352f6f22a981335aa6863a8d0e08847fb4`): seqframe 0.3.0, commit `e9dec2352f6f22a981335aa6863a8d0e08847fb4`, wheel `af4620e617fb76ff`, rustc 1.99.1 (58cf8f9c3 2026-10-13); run `4e15d583c7e06915`
  - ordering v1 (`65fee4d3bcc9a157`): 3 blocks of 2 trials after 1 warm-ups
  - Intel(R) Core(TM) i7-8700K CPU @ 3.70GHz, 4 usable CPUs, Debian GNU/Linux 13 (trixie)
- Same build: yes, so every ratio below is noise
- Interleaved: yes
- Data `wikimedia-ordered`: file `78b62dcb152671e4`, wikimedia_pageviews_2024_01_6h v0.2.0, large/ordered; catalog commit `25fb468bf3ab`, manifest `be1489b5766a2495`, which states the sources `c0e28485f8b05c6b`, `2a8debc61e70cc1a`, `16645a94ad518f2e`, `5c19b703d2656637`, `c8ce5ba028a0a20c`, `c2dda822b85a6211`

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
| first_last_alone | comparable | 1.303 s (1.299 s to 1.307 s) | 1.305 s (1.302 s to 1.312 s) | 0.118 / 0.093 | 1.002 | 1.000 to 1.013 | 1.006 | 1.002 | 0.985 |
| first_last_top | comparable | 4.425 s (4.406 s to 4.431 s) | 4.429 s (4.420 s to 4.459 s) | 0.065 / 0.070 | 1.004 | 0.999 to 1.009 | 1.004 | 1.004 | 1.055 |
| first_last_collect_top | comparable | 1.306 s (1.300 s to 1.318 s) | 1.303 s (1.301 s to 1.304 s) | 0.048 / 0.066 | 0.993 | 0.990 to 1.006 | 0.997 | 0.993 | 0.989 |
