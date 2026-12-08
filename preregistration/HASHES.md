# Preregistration hashes (paper 1)

This file publishes only the SHA-256 hashes of the analysis-plan files for paper 1.
The plan files themselves are not public yet. They will be released, unchanged, with the paper,
so anyone can check them against the hashes below.

- v1.0–v1.3 and the predictions file were frozen on 2026-12-03 (UTC), before the confirmatory data window opened.
  The hypothesis (H1′) was narrowed after exploratory looks at pilot days 2026-11-30 to 2026-12-03, so it was informed by them. Those pilot days are outside the confirmatory window, are excluded from the confirmatory analysis, and will be reported only as exploratory.
- v1.4 was frozen on 2026-12-04 01:08 UTC, before the first confirmatory day (2026-12-04) was recorded (01:27 UTC).
- v1.5 was frozen at 05:04 UTC. By then the 2026-12-04 record existed and the daily public site was already showing derived values for that day.
  The v1.5 rules were not chosen with reference to that record. Because the site is public, we cannot rule out that others saw it.
  v1.5 covers auxiliary and validation analyses only. Deviations are listed with the paper.
- v1.7 was frozen at 2026-12-07 16:34 UTC, during the confirmatory window, after one external review. It transcribes the already-frozen analysis code (62-v12.py, unchanged) and includes the v1.6 wording change to one sentence of the v1.4 support text; there is no separate v1.6 file. Decision rules and the analysis script are unchanged. The text was not chosen with reference to confirmatory values or decisions (only counts and missingness were checked, as allowed).
  Signed per-satellite values were publicly visible until the 2026-12-08 site update (listed with the deviations), so we cannot rule out that others saw them.
- Confirmatory data window: 2026-12-04 to 2027-03-03 (UTC days).
- The time this file was pushed to GitHub, and any third-party archive of this page,
  is the external evidence that these exact files existed by that time.

| File | SHA-256 | Frozen (UTC, author log) |
|---|---|---|
| 62-H1prime-addendum-v1.0.md | `bb5bce70627a75a8f23faed7d93e47b68ef3caca01ceeb7710b79a8275d8b51f` | 2026-12-03 09:53:44 |
| 62-H1prime-addendum-v1.1.md | `1636ca1b74c972f050b0f18286e6f458e5f25b8606ed8e184c34263483ae14c1` | 2026-12-03 10:10:40 |
| 62-H1prime-addendum-v1.2.md | `19a34f2dd624d279fab98b59721b06a5e0a1d47c1c7f2e26cf94240287461741` | 2026-12-03 11:32:02 |
| 68-predictions-v1.0.md | `c02c41d3d9cdb66528f4115937727719ba591cf0e216572daa627e827b1acd34` | 2026-12-03 11:32:02 |
| 62-H1prime-addendum-v1.3.md | `cc1e2bda9248c79a5f507c15e4884e31f4c2e8c70dc804d9b1c408f7a05687ed` | 2026-12-03 13:33:52 |
| 62-H1prime-addendum-v1.4.md | `70ee2a1552ac3d5843767cb1e2302e30d6ad4c9f26853b06b11305f6b913594f` | 2026-12-04 01:08:26 |
| 62-H1prime-addendum-v1.5.md | `35c0cfce94fdd6ede37f5b1d542b8ac764de7b6d0d10f6dcaf5111af356d5506` | 2026-12-04 05:04:41 |
| 62-H1prime-addendum-v1.7.md | `5db29b06739fa2ab8da1a98292dfb8c942e7cc4113534e1dbdcff6d8b43344dc` | 2026-12-07 16:34:40 |
| 62-H1prime-addendum-v1.8.md | `08480a7640f861c134ac6d958ec32a452c2653fbb5f419952c808593c61a982a` | 2026-12-08 14:30:49 |

v1.4 (added 2026-12-04) fixes only the wording to be used for each possible outcome; it does not change the decision rules.
v1.5 (added 2026-12-04) fixes the rules for auxiliary and validation analyses only; it does not change the decision rules or v1.4.
v1.7 (added 2026-12-07) transcribes the frozen analysis code and includes the v1.6 wording change (one sentence of v1.4 §1); it does not change the decision rules or v1.0–v1.5.
v1.8 (added 2026-12-08) adds the four reporting rules that the frozen code does not compute (extension, first/second half, control ±0.05, Starlink-minus-control ΔP) and the one entry point of the main run. It does not change the decision rules, thresholds, seed or the frozen code. It was frozen after eight rounds of external review, without any confirmatory value or decision opened (counts only). Script `62-report.py` `0c73ac7ab1f262463e4adcac8c6c3a34d798e032b93a90c81039c9e00c134388`.
Later, the main run's inputs are published here as lines of the form `- v1.8 extension record sha256: <hex>` and `- v1.8 input manifest sha256: <hex>`.

Interim count check (added 2026-12-08): `interim_counts.py` `6fd863576128308dbc89cd8377af1cfe454872e5ae0723915282e368e76936e2`.
It prints only how many rows and satellites each cell has (no values, signs or decision). It is not the analysis and does not change any rule.
An earlier version (`c2897cfe1012007fc0cbd0e18b76d149cf8e15bdf46d403a37873b94bf321d1e`, 2026-12-03) was not recorded publicly; the new one adds one count column.
