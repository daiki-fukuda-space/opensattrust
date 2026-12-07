# Changelog

## v0.1.1 — additive changes (unreleased)
- **Public output (about-me #33, 2026-12-07):** signed along-track values (`timing_signed_s`, `along_km`, `along_arc_km`) and sign-carrying stand-ins (`radial_km`, `cross_km`, `da_km`, `motion`) are no longer written to the site CSV / JSON / JS or to `history/`; `ost/public_guard.py` is an allow-list that stops the build otherwise. Scoring and the private record are unchanged. The site shows unsigned timing only.
- Before GP/SupGP comparison, objects with a CelesTrak SATCAT `DECAY_DATE` are excluded (`n_objects_excluded_decayed` in the summary). SATCAT is fetched at most once per day; a fetch failure does not stop the run. See METHODOLOGY §1 and [SatChecker #300](https://github.com/iausathub/satchecker/issues/300). Existing CSV columns are unchanged.
- New CSV column `timing_signed_s` (sign convention in METHODOLOGY §1); `timing_s` unchanged. The site's early/late wording now uses the signed value.
- New CSV column `env_width_estimated` in `approaches_latest.csv`; METHODOLOGY §4 and the site explain why nearly all pairs are WITHIN_ENVELOPE.
- METHODOLOGY and the site now state that TRUST means agreement with the operator model, not safety or accuracy.
- METHODOLOGY §8 Related work.

## v0.1.0 — method review (unreleased draft)
Two external reviews (method and implementation) were checked against the code and the data; see METHODOLOGY.md.

### Method / wording
- The premise is now stated up front (README, site, summary.json): the reference (operator SupGP) is the operator's own model, not ground truth. Every "error" is the disagreement between public GP and SupGP.
- New METHODOLOGY.md (JA/EN) covers threshold rationale, sensitivity analysis, the stale-vs-maneuver split, the envelope caveats, verification and the missing-day policy.
- `timing_s` is now the along-track **arc** divided by orbital speed. It used to be the 3-D error divided by 7.6 km/s. New column `along_arc_km`.
- New per-object `da_km` / `motion` columns (thrust-like heuristic from the change of SGP4 mean semi-major axis), plus summary counts.
- SupGP fits with RMS above 1 km are flagged (`ref_poor_fit`) and left out of the envelope.
- "Approaches" are counted and labelled as **pairs**.
- The TRUST boundary is documented as ≤ 5 km, matching the code. The precedence is written correctly (… > STALE > TRUST > WATCH).

### Reproducibility / robustness
- The 24 h approach window now starts at the GP fetch time, not at run time, so re-running a snapshot gives the same counts.
- A recorded history day is never silently rewritten (first write wins; `OST_HISTORY_OVERWRITE=1` to override).
- Missing days are shown as gaps on the site and in history and are never interpolated. An optional `history/<day>/missing.json` records the reason.
- Warnings are printed for skipped malformed rows and for GP/SupGP fetches more than 3 h apart.

### Code
- `approaches.main()` now uses the shared row builder and `write_outputs()`, removing about 150 duplicated lines. The method text now mentions the 25 km floor and the co-located collapse.
- The altitude-overlap mask is vectorised (numpy) and applied **before** screening, so only 1.14 M of 3.58 M pairs are screened.
- `refine_tca()` reports non-convergence, which is counted in the summary.
- Package-style imports: `python -m ost.score` and pytest work, and plain `cd ost && python score.py` still works.
- Small fixes: the ISS is identified by NORAD ID, dead code in `envelope_stats()` is removed (it now uses `common.percentile`), the unreachable branch in `collapse_colocated()` is removed, the redundant `[DTC]` check is removed, and the `classify()` docstring is fixed.

### Tests
- `tests/` adds SGP4 verification against the Vallado set (compiled and pure-Python), an OMM-vs-TLE check, classify/age_bin boundaries, RIC orthogonality, arc along-track, thrust-like labels, the co-located collapse, the overlap mask, `refine_tca` on a synthetic crossing, the envelope fallback, missing days and history immutability.
- `.github/workflows/tests.yml` runs them manually only and never contacts CelesTrak.
