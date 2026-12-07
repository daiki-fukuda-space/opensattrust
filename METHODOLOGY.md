# OpenSatTrust — Methodology / 方法論 (v0.1.0)

[日本語](#日本語) · [English](#english)

All numbers below come from the two snapshots published so far, **2026-11-30 (fetched 14:33 UTC)** and **2026-12-01 (fetched 01:28 UTC)**, about 11 hours apart. You can reproduce them with `scripts/sensitivity.py` on your own raw snapshots. Two days are too few for conclusions, so read every number as provisional.

---

## English

### 0. Premise: we measure disagreement, not truth error
The reference is the **operator-based Supplemental GP (SupGP)** that CelesTrak distributes. SpaceX supplies it for Starlink and NASA for the ISS, and CelesTrak fits it to SGP4. It is the operator's *own model*: a forward prediction that CelesTrak fits from its epoch onward. It is not a measured position. Every "error" in OpenSatTrust (`err_km`) is therefore the **disagreement between the public GP and the operator SupGP at the SupGP epoch**.

When the two disagree, the data alone cannot say which one is wrong. We still use SupGP as the reference for three reasons. The operator knows its own planned maneuvers. CelesTrak's own SupGP-vs-GP comparison uses it the same way. And its SGP4 fit residual is small: `RMS` in the SupGP files is in km, with a median of 0.20 km and a P99 of 0.46 km here. We flag SupGP fits with RMS above 1 km (`ref_poor_fit`, 15–17 objects per day) and leave them out of the envelope.

### 1. Pipeline
For each object, we take the latest public GP and the latest SupGP whose epoch had already passed at fetch time. We propagate the GP with SGP4 to the SupGP epoch and compare TEME positions. The result is the 3-D distance plus its radial, along-track and cross-track parts.

Before that comparison, objects that already have a decay date (`DECAY_DATE`) in the [CelesTrak SATCAT](https://celestrak.org/pub/satcat.csv) are excluded. SATCAT is fetched at most once per day and cached. If the fetch fails, the run continues without the filter and records `satcat_status` in `summary.json`. The number excluded is `n_objects_excluded_decayed`. This guard exists because a public “operational” or current-object list can still contain already-decayed objects ([SatChecker #300](https://github.com/iausathub/satchecker/issues/300)).

We also record `along_arc_km`, the in-plane phase angle multiplied by the radius. For errors under 100 km it equals the linear along-track part to within 0.05 km. For very large errors it stays meaningful where the linear part does not: for STARLINK-38337, the 3-D distance is 11,919 km, the linear along-track part is 5,742 km and the arc is 14,567 km.

`timing_s = |along_arc_km| / |v|` is the number of seconds the public orbit is early or late. It is 1,907 s for STARLINK-38337. Earlier versions used `3-D error / 7.6 km/s`.

`timing_signed_s = along_arc_km / |v|` keeps the sign (CSV column added in v0.1.1; `timing_s` is unchanged and equals its absolute value). **Sign convention:** the along-track axis points in the direction of motion of the operator (reference) orbit, and the arc is measured from the reference position to the public-GP position. **Positive** means the public orbit puts the satellite *ahead* of the operator orbit, so it predicts the satellite will arrive **early**. **Negative** means it is *behind*, so it predicts arrival **late**. The sign is the sign of `along_arc_km`, which equals the sign of `along_km`.

**Public-output policy (from 2026-12-07, about-me #33).** The public site data, the published CSVs and the daily history summaries no longer contain the signed along-track values: `timing_signed_s`, `along_km`, `along_arc_km`, and the columns whose sign stands in for them (`radial_km`, `cross_km`, `da_km`, `motion`). Only unsigned `timing_s` and `err_km` are published. The signed values are still computed and kept in a private record. They are withheld until the pre-registered primary analysis is finished and the owner has recorded approval; release is never automatic by date. `ost/public_guard.py` is an allow-list that stops the build if any other column or key reaches a public file. Files published before this date are not rewritten (git history is kept as is); see `preregistration/DEVIATIONS.md` in the plan record.

### 2. Classes and why each threshold is where it is
| Class | Rule | Rationale |
|---|---|---|
| UNUSABLE | err ≥ 100 km | About 13 s of along-track timing. This is far outside any envelope we observe (age-bin inlier P90 ≤ 22 km), so the element set is unfit for timing or approach work. |
| DIVERGED | err ≥ 25 km, **or** err ≥ max(10 km, 5 × the inlier median of the same age bin) | 25 km is the level CelesTrak itself uses in its public SupGP-vs-GP table ("worse than 25 km"). The relative rule flags objects that are outliers *for their age*. Only in the ≤ 12 h bins does it fall below 25 km (10.0–11.3 km); the 10 km floor keeps very fresh, very small errors from being flagged. |
| STALE | public GP age ≥ 2 days | The median age is 0.38–0.40 d, and only about 6% of objects are 1.5 d or older. |
| TRUST | err **≤** 5 km **and** age < 1.5 days | 5 km is about the P90 of the freshest inliers (5.0–7.0 km for 0–3 h) and about 0.7 s of timing. |
| WATCH | none of the above | |

The order of precedence is UNUSABLE > DIVERGED > STALE > TRUST > WATCH. Inliers are objects with err < 25 km and a good SupGP fit.

**What TRUST means (and does not).** The class name is kept, but `TRUST` only says that the public GP **agrees with the operator's own model** (within 5 km, with fresh data). It is **not** a guarantee of safety, and **not** a guarantee that the position is accurate: the operator model is itself a prediction, not a measured position (see §0). Do not read TRUST as "safe" or "correct".

**Sensitivity analysis (Starlink class shares, %, day 1 → day 2):**

| Variant | TRUST | WATCH | STALE | DIVERGED | UNUSABLE |
|---|---|---|---|---|---|
| baseline | 55.0 → 62.7 | 27.0 → 25.3 | 1.6 → 0.8 | 15.5 → 10.7 | 1.0 → 0.4 |
| TRUST 3 km / 7 km | 41.9 / 61.7 → 48.8 / 70.4 | | | | |
| TRUST age 1.0 d | 53.2 → 61.4 | | | | |
| DIVERGED 15 / 35 km | | | | 23.1 / 8.4 → 14.6 / 8.9 | |
| UNUSABLE 50 / 200 km | | | | | 2.7 / 0.4 → 2.8 / 0.2 |
| relative rule off | | | | 13.3 → 8.4 | |
| STALE 1.5 / 3 d | | | 2.5 / 0.2 → 2.2 / 0.2 | | |

Three things stand out:
- The 5 km TRUST line is the most sensitive knob: ±2 km moves TRUST by roughly 7 points.
- The relative rule adds only 2.2–2.3 points of DIVERGED.
- The **day-to-day change is robust**. TRUST rises by 6.9–9.3 points under every variant.

### 3. Stale data vs operator motion
**Test.** We take the SGP4 *mean* semi-major axis of the operator orbit at its epoch and of the public GP at the GP's own epoch (no drag applied), and define `da_km` as **later epoch minus earlier epoch**. `age_days` is the operator (SupGP) epoch minus the GP epoch. When `age_days` ≥ 0 (the usual case, GP older), `da_km` = operator − GP. When `age_days` < 0 (GP newer), the sign flips: `da_km` = GP − operator, so in both cases a positive value means the orbit went up over time. The motion labels below use |age| as the elapsed time.

**Age bins** (`age_bin`; edges inclusive on the right, by `age_days`): 0–3h (≤ 0.125 d), 3–12h (≤ 0.5 d), 12–24h (≤ 1 d), 1–2d (≤ 2 d), 2–4d (≤ 4 d), 4–10d (≤ 10 d), 10d+ (> 10 d). Rows with `age_days` < 0 get the label `GP newer` (`age_bin_idx` = −1) and are not used for the age-bin envelope.

**First principles.** Drag can only lower an orbit, and no faster than a generous ceiling: 0.5 km/day at 500 km, with a density scale height of 60 km. So:
- `da > +0.3 km` is labelled **raised**.
- `da < -(0.3 km + ceiling × age)` is labelled **lowered faster than drag**.

Both together count as *thrust-like*. The 0.3 km threshold is about 3.5 robust σ of fresh pairs (|age| < 3 h, err < 2 km, σ ≈ 0.07–0.09 km). This is a heuristic, not a maneuver assertion.

| | 11-30 | 12-01 |
|---|---|---|
| DIVERGED+UNUSABLE | 1,839 | 1,249 |
| …of which thrust-like | 233 (12.7%) | 200 (16.0%) |
| …energy-consistent (stale-like / drag-model) | 1,606 | 1,049 |
| median age, energy-consistent vs thrust-like | 1.08 d vs 0.30 d | 1.40 d vs 0.15 d |
| thrust-like share at a 0.2 / 0.5 km threshold | 31.6% / 7.6% | 26.9% / 11.9% |

**Reading.** Most large disagreements are not maneuver-like. They come with older public GP and are almost purely along-track: the median |along| / err is 1.00. That is the signature of an orbit-energy (period) mismatch growing with time. The unmodeled Δa × age predicts a median 0.67–0.74 of the observed error.

Two cautions:
- Thrust-like cases are concentrated in young data, and in the 350–450 km and 500–540 km bands where satellites are moving (18–20% and 48–55% thrust-like, against about 2% at 450–500 km).
- A low-thrust maneuver spread over the whole interval is indistinguishable from drag mismodelling with this test, so "energy-consistent" is not proof of no maneuver.

**What moved TRUST from 55.0% to 62.7%?**
- **Not a method change.** The same code reproduces both days exactly (6,147 and 7,010 TRUST).
- **Not maneuvers.** Thrust-like objects fell from 631 to 526, worth under 1 point, and TRUST within the 12–24 h bin barely changes when thrust-like objects are removed (33.5 → 34.0% and 45.8 → 46.2%).
- **The age mix explains about half (+4.0 points).** The two fetches were taken at different times of day, so the age distribution differs: objects 1–1.5 d old were 12.3% vs 6.5%, and GP newer than SupGP was 0.3% vs 7.4%.
- **Better agreement at the same age explains the other half (+4.7 points).** In the 12–24 h bin, TRUST rose from 33.5% to 45.8% and the median error fell from 8.9 to 5.7 km.

Lesson: **the share depends on fetch time.** Daily comparisons need a fixed fetch hour. The daily run is now scheduled each morning (≈ 01:30 UTC), and each history row shows its fetch time.

**Strata (12-01).**
- 6-digit NORAD IDs (new launches): median 8.7 km vs 2.9 km for 5-digit IDs; DIVERGED+UNUSABLE 35% vs 10%.
- Launched within 30 days: median 13.4 km (n = 25).
- Launched 90 d – 1 y: median 5.7 km, thrust-like only 0.8%, older GP (median 0.53 d). This group looks like a GP-update-cadence effect rather than maneuvering.
- More than 1 y since launch: median 2.5 km.

### 4. The close-approach envelope (a covariance-free approximation)
For each object at the time of closest approach (TCA), the envelope is `max(measured err, inlier P90 of the age bin at TCA)`.
- Objects without SupGP (debris, most bright objects) use the Starlink P90 as an estimate, which may be optimistic for debris.
- Empty age bins (4–10 d, 10 d+) fall back to the oldest bin that has a P90, with a 25 km floor when the GP is 4+ days old.
- We label a pair WITHIN when miss < env(A) + env(B). The linear sum is more conservative than a root-sum-square (RSS).
- There is no covariance and no probability.
- **Why almost every pair is WITHIN_ENVELOPE.** The partner object (debris, bright objects) has no operator SupGP, so its width is not measured: it is the age-bin inlier P90 of Starlink (an estimate), and that estimate is large (about 21 km each). In the 2026-12-02 data this applies to 27,529 of 27,721 rows (99.3%). Two such widths add up to roughly 42 km, so any pair under about 25 km falls inside. The label therefore mostly says "public data cannot resolve this", not "measured and found within tolerance". The column `env_width_estimated` (True/False, added in v0.1.1) flags every row where at least one object's width is such an estimate. False means both objects have a measured error; the width actually used can still be the age-bin P90, because each width is max(measured error, age-bin P90). Filter on False to see the few rows where both objects' errors were measured.

**What "6,343 pairs within 25 km" means.** It counts **(Starlink, other) pairs** whose computed public-GP miss is below 25 km at least once in the 24 h window, one row per pair. It is *not* a count of dangerous conjunctions.

The counts scale like d²: under 1, 5, 10, 25 and 50 km we find 12, 332, 1,123, 6,343 and 28,006 pairs, against a d² expectation of 300 for 5 km and 7,500 for 25 km starting from 12. Random crossings in crowded shells produce exactly that. At 25 km almost every pair is WITHIN (6,336 / 6,343), because the envelope sum is itself about 42 km. So the label means "public data cannot resolve this", not "close".

**Envelope sensitivity (12-01, label counts for pairs within 25 km / within 50 km):**

| Envelope statistic | WITHIN / OUTSIDE (< 25 km) | WITHIN / OUTSIDE (< 50 km) |
|---|---|---|
| inlier P50 | 3,522 / 2,821 | 5,481 / 22,524 |
| **inlier P90 (current)** | **6,336 / 7** | **17,612 / 10,393** |
| inlier P99 | 6,343 / 0 | 25,384 / 2,621 |
| all objects P90 (no 25 km truncation) | 6,339 / 4 | 26,304 / 1,701 |
| current P90, RSS instead of a sum | 6,072 / 271 | — |

The 25 km truncation makes P90 optimistic per object (1–2 d bin: 21 km truncated vs 55 km untruncated). It barely changes the < 25 km label, but it changes the < 50 km label a lot.

### 5. Verification
- **SGP4 against the Vallado verification set.** We test the `SGP4-VER.TLE` / `tcppver.out` files shipped in python-sgp4, for both the compiled and the pure-Python implementation. Over 666 reference states the worst position difference is 0.12 mm (the print precision of the reference file).
- **OMM path.** The OMM path we actually use matches the TLE path to under 1 m.
- **Independent recomputation.** For 300 random objects we reread the raw CSV directly and recompute with pure-Python SGP4 and numpy geometry. The largest difference from the published `err_km` and `along_km` is 0.00005 km, which is rounding.
- **Screening recall.** For 300 random Starlinks against all altitude-overlapping objects, a 1 s brute force with linear miss inside each step finds 177 pairs under 25 km. The 60 s screen finds all 177 (recall 100%), and 755 of 756 under 50 km. The one it missed was at 49.3 km, at the screening edge. Miss distances agree to under 1 m.
- **TCA refinement.** The refinement now reports non-convergence: 12 of 29,777 candidates on 12-01, with 0 SGP4 failures.
- **Unit tests** (`tests/`, about 40 tests, no network) cover:
  - `classify()` boundaries and precedence, and `age_bin()` boundaries
  - `ric()` orthogonality and the arc vs linear along-track
  - the thrust-like labels on synthetic orbits
  - `collapse_colocated()`, the vectorised altitude mask against the scalar check, and `refine_tca()` on a synthetic crossing with a known TCA
  - the envelope fallback floor, and missing-day handling

  Run them with `python -m pytest tests`. CI: `.github/workflows/tests.yml` (manual only; never contacts CelesTrak).

### 6. Missing days (single-machine risk)
The daily run happens on one maintainer machine, the only CelesTrak fetcher. If it misses a day:
- the day stays **missing**: it gets no `history/` entry, or an optional `history/YYYY-MM-DD/missing.json` with a reason;
- the site and `history` show it as a gap ("欠測 / no data");
- values are **never interpolated or back-filled** from a later fetch, because a later fetch is a different snapshot;
- the manual fallback workflow may be run *that same UTC day* only if no fetch has happened, and that is noted in the commit message.

Trend statistics must state the number of missing days in their window.

### 7. Not done / limits
- There is no covariance and no collision probability. This is not for operational use.
- We compare at a single epoch, not over CelesTrak's 6 h comparison span.
- Approach partners are limited to cached bright objects, stations and Cosmos 2251 debris; Starlink–Starlink pairs are excluded.
- Two days of data so far.


### 8. Related work
OpenSatTrust is not the first comparison of public orbit data with operator data. Related work we know of:
- T. S. Kelso and K. Kuciapinski, "Understanding and Mitigating Data Limitations for Conjunction Assessments", IAC-25-A6.7.1, 76th International Astronautical Congress, Sydney, 2025. [PDF](https://celestrak.org/publications/IAC/2025/IAC-25%2CA6%2C7%2C1%2Cx99453%2CPaper.pdf). Uses CelesTrak's SupGP-vs-GP comparison (RMS difference) to show where public GP lags behind operator data. On one snapshot it reports 1,031 of 8,381 Starlink entries with SupGP (12.3%) with a GP RMS over 25 km.
- J. Huang, H. Wei and X. Zou, "Accuracy Assessment and Comparative Analysis of Operator Ephemeris and TLE Data for the Starlink Constellation", Geomatics and Information Science of Wuhan University, 2026, DOI 10.13203/j.whugis20260018. [Page](https://ch.whu.edu.cn/en/article/doi/10.13203/j.whugis20260018). Compares Starlink operator ephemerides with TLEs.
- C. Constant, S. Bhattarai and M. Ziebart, "Limitations of Current Practices in Uncooperative Space Surveillance: Analysis of Mega-Constellation Data Time-Series", AMOS Conference 2023. [PDF](https://amostech.com/TechnicalPapers/2023/Poster/Constant.pdf). Compares TLEs from observation-based (uncooperative) and operator-ephemeris-based (cooperative) data for Starlink and OneWeb; it reports a 72-hour comparison against operator ephemerides and a 400-day time series.
- H. Krantz, E. C. Pearce and A. Block, "The Steward Observatory LEO Satellite Photometric Survey", PASP 135, 095003 (2023), DOI 10.1088/1538-3873/acf40c. [Page](https://doi.org/10.1088/1538-3873/acf40c). Ground-based optical survey of Starlink and OneWeb satellites that also checks how well available TLEs predict the observed positions.

The comparison itself therefore is not new. What OpenSatTrust adds is a small thing: it repeats the same comparison for the whole constellation **every day, keeps each day's record, and publishes it as a time series** that anyone can reproduce. We have not compared our numbers with those papers and do not claim agreement with them.

---

## 日本語

### 0. 前提：測っているのは「真実とのずれ」ではなく「食い違い」
基準は、CelesTrak が配布する**運用者由来の Supplemental GP（SupGP）**です。Starlink は SpaceX、ISS は NASA が出した軌道を、CelesTrak が SGP4 にあてはめたものです。これは運用者自身の**モデル**です。エポックから先に向けた予測にあてはめたもので、実際に測った位置ではありません。

したがって本プロジェクトの「誤差」（`err_km`）は、すべて **SupGP のエポックでの公開 GP と運用者 SupGP の食い違い**です。2つが食い違ったとき、どちらが間違っているかはデータだけでは決められません。

それでも SupGP を基準にする理由は3つです。運用者は自分の予定した軌道変更を知っています。CelesTrak 自身の比較表も同じ使い方をしています。そして SGP4 へのあてはめ残差（SupGP ファイルの `RMS`、単位 km）が小さく、今回は中央値 0.20 km、P99 0.46 km でした。RMS が 1 km を超える SupGP は `ref_poor_fit` として印を付け（1日15〜17機）、包絡線の計算から外します。

### 1. 手順
各機について、最新の公開 GP と、取得時点でエポックを過ぎていた最新の SupGP を使います。公開 GP を SGP4 で SupGP のエポックまで伝搬し、TEME 座標の位置を比べます。結果は3次元距離と、半径・進行方向・軌道面に垂直な方向の内訳です。

比べる前に、[CelesTrak の衛星台帳（SATCAT）](https://celestrak.org/pub/satcat.csv) で落下日（`DECAY_DATE`）がある物体は除外します。SATCAT は1日1回だけ取得してキャッシュします。取得に失敗した日は除外せず、従来どおり比較し、`summary.json` の `satcat_status` に記録します。除外した件数は `n_objects_excluded_decayed` です。公開の「運用中」一覧にも落下済みが混ざることがあるためです（[SatChecker #300](https://github.com/iausathub/satchecker/issues/300)）。

進行方向のずれは `along_arc_km`（軌道面内の位相角×半径）でも記録します。100 km 未満では、直線で測った進行方向成分との差は 0.05 km 以内です。ずれが非常に大きいと直線の成分は意味を失いますが、弧の長さは意味を保ちます。STARLINK-38337 では、3次元距離が 11,919 km、直線の進行方向成分が 5,742 km、弧の長さが 14,567 km です。

`timing_s` は |弧の長さ| ÷ 軌道速度で、公開軌道が何秒早いか遅いかを表します。STARLINK-38337 では 1,907 秒です。以前は「3次元距離 ÷ 7.6 km/s」で計算していました。

`timing_signed_s = along_arc_km ÷ |v|` は符号を残した列です（v0.1.1 で追加。`timing_s` は変えず、その絶対値と同じです）。**符号の決め方：** 進行方向は運用者（基準）軌道の進む向きで、基準位置から公開GP位置までの弧を測ります。**正**は、公開軌道が衛星を運用者軌道より進行方向の**前**に置く＝衛星が**早く**来ると予測する、という意味です。**負**は**後ろ**＝**遅く**来ると予測する、という意味です。符号は `along_arc_km`（`along_km` と同じ符号）のものです。

**公開する出力の方針（2026-12-07〜、about-me #33）。** 公開サイトのデータ、公開 CSV、日次の history 要約には、符号つきの進行方向の値（`timing_signed_s`、`along_km`、`along_arc_km`、および符号が代わりになる列 `radial_km`・`cross_km`・`da_km`・`motion`）を載せません。公開するのは符号なしの `timing_s` と `err_km` だけです。符号つきの値の計算と非公開の記録は続けます。事前登録の主解析が終わり、所有者が承認を記録するまで公開せず、日付で自動解禁はしません。`ost/public_guard.py` は許可リスト方式で、これ以外の列やキーが公開ファイルに入るとビルドを止めます。この日より前に公開したファイルは書き換えません（git の履歴はそのまま）。

### 2. 判定としきい値の根拠
| 判定 | 条件 | 根拠 |
|---|---|---|
| UNUSABLE | 誤差 ≥ 100 km | 進行方向で約13秒の時刻ずれです。観測される包絡線（古さ区分の P90 は 22 km 以下）を大きく超えます。 |
| DIVERGED | 誤差 ≥ 25 km、または 同じ古さ区分の中央値の5倍以上かつ 10 km 以上 | 25 km は CelesTrak の公開比較表（25 km より悪いもの）と同じ水準です。相対ルールは「その古さにしては外れ値」の機体を拾います。25 km より厳しくなるのは12時間以内の区分だけで、実際の値は 10.0〜11.3 km です。10 km の下限は、ごく新しい小さな誤差を誤って拾わないためです。 |
| STALE | 公開 GP の古さ ≥ 2日 | 古さの中央値は 0.38〜0.40 日で、1.5 日以上は全体の約 6% だけです。 |
| TRUST | 誤差 **5 km 以下** かつ 古さ < 1.5日 | 5 km は最も新しい区分（0〜3時間）の P90（5.0〜7.0 km）とほぼ同じで、時刻にすると約0.7秒です。 |
| WATCH | 上のどれでもない | |

**TRUST の意味（と、意味しないこと）。** 名前は残しますが、`TRUST` が示すのは「公開 GP が**運用者自身のモデルと一致している**（誤差5 km 以下で、データも新しい）」ことだけです。**安全の保証ではなく、位置が正確だという保証でもありません。** 運用者のモデルも測った位置ではなく予測だからです（§0）。TRUST を「安全」「正しい」と読まないでください。

感度分析は英語版の表のとおりです。わかったことは3つです。
- 一番効くのは TRUST の 5 km です。±2 km で TRUST の割合が約7ポイント動きます。
- 相対ルールが足している DIVERGED は 2.2〜2.3 ポイントだけです。
- **2日間の変化は頑健です。** どのしきい値にしても TRUST は 6.9〜9.3 ポイント上がります。

### 3. 「古いデータ」と「運用者が動かした」を分ける
**検証の方法。** 運用者軌道のエポックでの SGP4 平均長半径と、公開 GP 自身のエポックでの平均長半径（抗力は当てない）を比べ、**後のエポック − 前のエポック** を `da_km` とします。`age_days` は「運用者（SupGP）のエポック − GP のエポック」です。`age_days` ≥ 0（ふつうの場合、GP の方が古い）なら `da_km` = 運用者 − GP、`age_days` < 0（GP の方が新しい）なら符号が逆になり `da_km` = GP − 運用者です。どちらでも、正の値は「時間とともに軌道が上がった」を意味します。下のラベルの経過日数には |age| を使います。

**年齢の区分**（`age_bin`。`age_days` で判定し、右端を含む）：0–3h（≤ 0.125 日）、3–12h（≤ 0.5 日）、12–24h（≤ 1 日）、1–2d（≤ 2 日）、2–4d（≤ 4 日）、4–10d（≤ 10 日）、10d+（10 日超）。`age_days` < 0 の行は `GP newer`（`age_bin_idx` = −1）とし、年齢区分の誤差の幅には使いません。

**第一原理。** 大気抵抗は軌道を下げることしかできず、下げる速さにも上限があります（500 km で 0.5 km/日、密度のスケールハイト 60 km という甘めの上限）。そこで、
- `da` が +0.3 km より大きければ「上昇」、
- `da` が −(0.3 km + 上限×経過日数) より小さければ「抗力より速い降下」

とし、この2つを合わせて「推力らしい」と呼びます。0.3 km は、ほぼ同時刻の新しいペアのばらつき（σ ≈ 0.07〜0.09 km）の約3.5倍です。目安であり、軌道変更があったと断定するものではありません。

**結果。** DIVERGED+UNUSABLE のうち推力らしいものは、11/30 が 233/1,839（12.7%）、12/01 が 200/1,249（16.0%）です。しきい値を 0.2〜0.5 km に変えると 8〜32% の幅になります。

残りの大半は、古い公開データ（中央値 1.1〜1.4 日）と一緒に起きていて、ずれはほぼ進行方向だけです。これは周期のずれが時間とともに育つときの形です。予測されない長半径の差×経過日数で、観測された誤差の約7割（中央値 0.67〜0.74）を説明できます。

注意が2つあります。推力らしい機体は、新しいデータと、動いている高度帯（350〜450 km と 500〜540 km）に集中しています。また、区間全体にわたる弱い連続推力は、この方法では抗力のモデル誤差と区別できません。

**TRUST が 55.0% から 62.7% に動いた理由**
- **方法の変更ではありません。** 同じコードで両日の結果を完全に再現できました。
- **軌道変更でもありません。** 推力らしい機体は 631 から 526 に減っただけで、影響は1ポイント未満です。
- **約半分（+4.0 ポイント）は古さの構成の違いです。** 2回の取得時刻が 23:33 JST と 10:28 JST で約11時間違ったため、データの古さの分布が変わりました。
- **残りの半分（+4.7 ポイント）は、同じ古さでも一致が良くなったことです。** 12〜24時間の区分では TRUST が 33.5% から 45.8% に上がりました。

教訓は、**割合は取得時刻に左右される**ことです。日々の比較には取得時刻をそろえる必要があります。毎日の取得は朝（01:30 UTC ごろ）に固定し、履歴の表に取得時刻を表示します。

**層別。** 6桁の NORAD 番号（新しい衛星）は中央値 8.7 km で、5桁の 2.9 km より大きくなっています。打ち上げから30日以内は 13.4 km、1年以上は 2.5 km です。

### 4. 接近の包絡線（共分散を使わない近似）
各物体の最接近時刻での包絡線は max（実測の誤差, 同じ古さ区分の P90）です。2機の包絡線の合計と比べます。合計は単純な足し算で、二乗和の平方根（RSS）より保守的です。

「25 km 未満が 6,343 組」は、**組（Starlink 1機×相手1個）の数**です。危険な接近の数ではありません。組の数は距離の2乗にほぼ比例し（1 / 5 / 10 / 25 / 50 km 未満で 12 / 332 / 1,123 / 6,343 / 28,006 組）、混んだ高度帯でランダムにすれ違うだけで生まれる数です。

25 km 未満ではほぼ全部が「範囲内」になります。包絡線の合計そのものが約 42 km あるためです。つまりこのラベルの意味は「公開データでは判断できない」です。P50 / P99 / 25 km で切らない場合 / RSS での感度分析は英語版の表のとおりです。

**ほぼ全件が WITHIN_ENVELOPE になる理由。** 相手側の物体（デブリや明るい物体）には運用者の SupGP がなく、誤差の幅は測れません。代わりに Starlink の同じ古さの区分の P90（推定値）を使い、その値が大きい（1個あたり約21 km）のです。2026-12-02 のデータでは 27,721 行のうち 27,529 行（99.3%）がこれにあたります。推定の幅を2つ足すと約42 kmになるので、25 km 未満の組はほぼ必ず範囲内に入ります。つまりラベルは「測ったうえで許容内だった」ではなく、「公開データでは判断できない」という意味が大半です。列 `env_width_estimated`（True/False。v0.1.1 で追加）は、少なくとも片方の幅が推定値の行に付きます。False は両方の機体に実測誤差があるという意味です。ただし各機の幅は max(実測誤差, 年齢区分の P90) なので、使った幅が P90 の場合もあります。False で絞ると、両機の誤差を測れた少数の行だけが見えます。

### 5. 検証
- **SGP4 の検証。** Vallado の検証セット（python-sgp4 同梱）で、C++ 版と純 Python 版の両方を確かめました。666 時点で最大差は 0.12 mm（参照ファイルの表示桁の分）です。実際に使う OMM 経路と TLE 経路の差は 1 m 未満です。
- **独立な再計算。** 無作為に選んだ 300 機を、生データから純 Python 版 SGP4 と numpy で計算し直しました。公開値との最大差は 0.00005 km（四捨五入の分）です。
- **見落としの確認。** 300 機について 60 秒刻みのスクリーニングを1秒刻みの総当たりと比べました。25 km 未満の取りこぼしは 0 件（177/177）、50 km 未満は 755/756 です。
- **最接近時刻の精密化。** 収束しなかった件数を数えるようにしました（12/01 は 29,777 件中 12 件）。
- **テスト。** `tests/` に約40件あり、`python -m pytest tests` で実行できます。CI は手動実行のみで、CelesTrak には接続しません。

### 6. 欠測日（1台運用のリスク）
- 記録が取れなかった日は**欠測**として明示します。理由は `history/YYYY-MM-DD/missing.json` に書けます。
- **補間も、後日のデータでの穴埋めもしません。**
- 手動の予備ワークフローは、その日（UTC）にまだ取得していない場合に限って実行できます。その場合は予備で取得したことをコミットメッセージに残します。
- 傾向を出すときは、期間内の欠測日数を必ず書きます。

### 7. 限界
衝突確率も共分散もありません。運用には使えません。比較はエポックの1時点だけです。接近の相手は一部の物体だけです。記録はまだ2日分です。

### 8. 関連研究
公開軌道データと運用者データを比べる試みは、これが最初ではありません。知っている範囲の先行研究です。
- T. S. Kelso, K. Kuciapinski「Understanding and Mitigating Data Limitations for Conjunction Assessments」IAC-25-A6.7.1、第76回国際宇宙会議（シドニー、2025）。[PDF](https://celestrak.org/publications/IAC/2025/IAC-25%2CA6%2C7%2C1%2Cx99453%2CPaper.pdf)。CelesTrak の SupGP と GP の比較（RMS の差）で、公開 GP が運用者データに遅れる場面を示しています。ある時点では、SupGP のある Starlink 8,381 件のうち 1,031 件（12.3%）で GP の RMS が 25 km を超えたと報告しています。
- J. Huang, H. Wei, X. Zou「Accuracy Assessment and Comparative Analysis of Operator Ephemeris and TLE Data for the Starlink Constellation」武漢大学 測絵与信息科学誌、2026、DOI 10.13203/j.whugis20260018。[ページ](https://ch.whu.edu.cn/en/article/doi/10.13203/j.whugis20260018)。Starlink の運用者エフェメリスと TLE を比べています。
- C. Constant, S. Bhattarai, M. Ziebart「Limitations of Current Practices in Uncooperative Space Surveillance: Analysis of Mega-Constellation Data Time-Series」AMOS 2023。[PDF](https://amostech.com/TechnicalPapers/2023/Poster/Constant.pdf)。観測にもとづく TLE（非協力）と運用者エフェメリスにもとづく TLE（協力）を、Starlink と OneWeb で比べています。運用者エフェメリスとの72時間の比較と、400日の時系列があります。
- H. Krantz, E. C. Pearce, A. Block「The Steward Observatory LEO Satellite Photometric Survey」PASP 135, 095003（2023）、DOI 10.1088/1538-3873/acf40c。[ページ](https://doi.org/10.1088/1538-3873/acf40c)。Starlink と OneWeb の地上光学観測で、既存の TLE がどれだけ観測位置を予測できたかも調べています。

つまり、比較そのものは新しくありません。OpenSatTrust が足すのはささやかな点で、同じ比較を全機について**毎日くり返し、各日の記録を残し、時系列として公開する**ことです。誰でも再現できます。これらの論文の数値と自分の数値を突き合わせてはおらず、一致しているとも主張しません。
