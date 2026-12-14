# OpenSatTrust

**公開の軌道は、運用者の軌道とどこまで一致する？ — How closely do public orbits agree with operator orbits?**<br>
公開の軌道と運用者自身の軌道、その食い違いを毎日はかる / Measuring, every day, how far public orbits and the operators' own orbits disagree.

🌐 **Live site / サイト：<https://daiki-fukuda-space.github.io/opensattrust/>** · Data: [summary.json](https://daiki-fukuda-space.github.io/opensattrust/data/summary.json) · [trust_latest.csv](https://daiki-fukuda-space.github.io/opensattrust/data/trust_latest.csv)

[日本語](#日本語) · [English](#english)

> 📐 **前提 / Premise:** 基準にしている運用者の軌道（SupGP）も**運用者自身のモデル**で、真値ではありません。ここでの「誤差」はすべて**公開 GP と運用者 SupGP の食い違い**です。 The reference (operator SupGP) is **the operator's own model, not ground truth**; every "error" here is the **disagreement between public GP and operator SupGP**. → [METHODOLOGY.md](METHODOLOGY.md)（しきい値の根拠・感度分析・検証 / threshold rationale, sensitivity, verification）
>
> ⚠️ **Not a collision probability. Not for operational use.** OpenSatTrust is an independent research and education project built only from public data. It is not affiliated with, endorsed by, or speaking for CelesTrak, the U.S. Space Force, SpaceX, NASA, the IAU, or any satellite operator. See [DISCLAIMER.md](DISCLAIMER.md).

---

## 日本語

### これは何？
誰でも使える**公開の軌道データ**（CelesTrak の GP / SGP4）と、**運用者自身が出している軌道**（CelesTrak 経由の Supplemental GP：Starlink は SpaceX、ISS は NASA）を、毎日1回、1機ずつ突き合わせます。

- どの衛星の公開軌道が運用者の軌道と「よく一致している」か、「大きく食い違っている」かを 5段階で示します（TRUST / WATCH / STALE / DIVERGED / UNUSABLE）。
- 公開データだけで計算した「今後24時間の近いすれ違い」に、そのずれの大きさ（誤差の幅）を添えて示します。
- 結果は静的サイト（探検モード / 研究者モード、日本語・英語）と CSV / JSON で公開します。

### 判定のしかた（要約）
| 判定 | 条件（GP と SupGP の3次元距離 = 誤差、GP の古さ = age） |
|---|---|
| UNUSABLE | 誤差 ≥ 100 km |
| DIVERGED | 誤差 ≥ 25 km、または 同じ古さの区分の中央値の5倍以上 かつ ≥ 10 km |
| STALE | age ≥ 2 日 |
| TRUST | 誤差 ≤ 5 km かつ age < 1.5 日（運用者モデルと**一致**しているだけ。安全や正確さの保証ではありません） |
| WATCH | 上のどれでもない |

優先順は UNUSABLE ＞ DIVERGED ＞ STALE ＞ TRUST ＞ WATCH。すれ違いの「誤差の幅」は、機体ごとに max(測った誤差, 同じ古さの区分の P90) とし、2機の合計と最接近距離を比べます。共分散を使わない簡易な近似です。しきい値の根拠と感度分析は [METHODOLOGY.md](METHODOLOGY.md)。

CSV の追加列（既存の列は変えていません）：`trust_latest.csv` の `timing_signed_s`（正＝公開軌道が衛星を運用者軌道より前に置く＝早く来ると予測。絶対値は `timing_s`。内部の CSV の列で、公開する CSV からは除いています。下の「公開する出力の方針」を参照）、`approaches_latest.csv` の `env_width_estimated`（True＝少なくとも片方の誤差の幅が年齢区分の P90 による推定値。False＝両機に実測誤差がある。ただし幅は max(実測誤差, P90) なので、使った幅が P90 の場合もある）。詳しくは METHODOLOGY.md。 また、比べる前に CelesTrak の衛星台帳（SATCAT）で落下日がある物体を除外し、件数を `n_objects_excluded_decayed` に出します（既存の列はそのまま）。

**公開する出力の方針（2026-12-07〜、about-me #33）。** 公開サイトのデータ、公開 CSV、日次の history 要約には、符号つきの進行方向の値（`timing_signed_s`、`along_km`、`along_arc_km`、および符号が代わりになる列 `radial_km`・`cross_km`・`da_km`・`motion`）を載せません。公開するのは符号なしの `timing_s` と `err_km` だけです。符号つきの値の計算と非公開の記録は続けます。事前登録の主解析が終わり、所有者が承認を記録するまで公開せず、日付で自動解禁はしません。`ost/public_guard.py` は許可リスト方式で、これ以外の列やキーが公開ファイルに入るとビルドを止めます。この日より前に公開したファイルは書き換えません（git の履歴はそのまま）。

### 最初の2日間の記録（`history/` の要約から。最新はサイトの「毎日の記録」）
| 日付 (取得日 UTC) | 取得時刻 UTC | Starlink 機数 | TRUST | DIVERGED+UNUSABLE | 誤差 ≥ 25 km | 中央値 km | P90 km | ISS km | 25 km 未満の組 |
|---|---|---|---|---|---|---|---|---|---|
| 2026-11-30 | 14:33 | 11,181 | 55.0% | 16.4% | 14.3% | 3.98 | 30.0 | 1.05 | 6,372 |
| 2026-12-01 | 01:28 | 11,179 | 62.7% | 11.2% | 8.9% | 3.09 | 21.5 | 0.25 | 6,338 |

1日ごとに数字は動きます。最初の2回は取得時刻が約11時間ずれており、TRUST の差（+7.7 ポイント）の約半分はデータの古さの構成の違いで説明できます（方法の変更でも軌道変更でもありません。[METHODOLOGY.md §3](METHODOLOGY.md)）。「25 km 未満の組」は Starlink 1機×相手1個の**組の数**で、危険な接近の数ではありません。記録できなかった日は「欠測」として示し、補間しません。

### 使い方
```bash
python -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
(cd site && npm ci)
scripts/run_daily.sh          # CelesTrak から1日1回だけ取得 → 判定 → サイト生成
cd site && python3 -m http.server 8765 --bind 127.0.0.1
```
再現したいときは `OST_WINDOW_START=2026-12-01T01:28:57+00:00` のように、すれ違い計算の開始時刻を固定できます。

テスト（ネット接続なし）：`pip install -r requirements-dev.txt && python -m pytest tests`。感度分析の再現：`OST_RAW=data/raw python scripts/sensitivity.py`。

### CelesTrak への配慮
- **取得は原則1か所だけ**：毎日の計算は1台のメンテナ用マシンで行い、完成したサイトを `gh-pages` に、日次の要約を `history/` に送ります。GitHub のワークフローは手動の予備で、定期実行はしません（CelesTrak に二重の負荷をかけないため）。
- 取得はメンテナ用1台の**1日1回の定時実行**です。通常は**1日15リクエスト**：サイト用6（GP `starlink`/`stations`/`visual`/`cosmos-2251-debris`、SupGP `starlink`/`iss`）、研究用の比較6（GP `iridium-NEXT`/`oneweb`/`gps-ops`、SupGP `iridium`/`oneweb`/`gps`。非公開）、SATCAT 1、非公開の再突入アーカイブ用の落下情報ページ2。生データはコミットしません。
- 公式に文書化された `gp.php` / `sup-gp.php` の CSV 形式（ほかは SATCAT と落下情報の2ページ）だけを使い、gzip 圧縮で取得します。
- **再試行（box から CelesTrak へのすべての取得）**：**HTTP エラー（4xx/5xx）とリダイレクト（3xx。追いかけません）では取り直しません。** 通信エラー、または応答が途中で切れた・壊れていたときに限り、60秒あけて1回だけ取り直します。取得に失敗した日は前日のサイトがそのまま残ります。
- SATCAT と落下情報の2ページも同じ決まりです。2回続けて失敗したら、そのファイルは止めます。比較用6ファイルは、それでも残ったエラーが出たらその日の残りを止めます。
- 失敗が重なった日の上限は**30リクエスト**（サイト用12＋比較用12＋SATCAT 2＋落下情報4）です。メンテナ用マシンが止まった日に限り、別のメンテナ用マシンが GP / SupGP の10ファイル（`visual`・`cosmos-2251-debris`・SATCAT は除く）を1回ずつ取ることがあります（通信エラーのときだけ60秒あけて1回取り直し、HTTP エラーでは取り直しません。計算には使わず、別に保管します）。予備まで含めた上限は50です。
- サイトには生の GP / SupGP 要素を載せません。地球儀の位置は表示用の近似です。

### データとライセンス
- コード：MIT（[LICENSE](LICENSE)）
- 軌道データ：CelesTrak 由来。CelesTrak の利用方針に従ってください。詳しくは [DATA_NOTICE.md](DATA_NOTICE.md)。
- フォント：SIL Open Font License 1.1（`site/assets/fonts/OFL.md`）。その他は [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)。
- 引用：[CITATION.cff](CITATION.cff)

---

## English

### What is this?
Once a day, OpenSatTrust compares **public orbital data** (CelesTrak GP, for SGP4) with **the operators' own orbits** (CelesTrak Supplemental GP: SpaceX for Starlink, NASA for the ISS), one object at a time.

- Every Starlink satellite gets one of five classes — TRUST / WATCH / STALE / DIVERGED / UNUSABLE — describing how closely its public orbit agrees with the operator's own orbit (agreement, not accuracy or safety).
- A public-data-only 24-hour close-approach screen is shown together with an error envelope, so readers can see how large the public-vs-operator disagreement is relative to the public miss distance.
- Results are published as a static bilingual site (Explore mode and Research mode) plus CSV / JSON downloads.

### Classes (summary)
| Class | Rule (error = 3-D distance between GP and SupGP at the SupGP epoch; age = GP age) |
|---|---|
| UNUSABLE | error ≥ 100 km |
| DIVERGED | error ≥ 25 km, or ≥ 5× the inlier median of the same age bin and ≥ 10 km |
| STALE | age ≥ 2 days |
| TRUST | error ≤ 5 km and age < 1.5 days (means **agreement with the operator model** only; not a guarantee of safety or accuracy) |
| WATCH | none of the above |

Priority: UNUSABLE > DIVERGED > STALE > TRUST > WATCH. For close approaches, each object's envelope is max(measured error, age-bin inlier P90); the pair's envelope sum is compared with the computed miss distance. This is a covariance-free approximation. Threshold rationale and sensitivity analysis: [METHODOLOGY.md](METHODOLOGY.md).

Added CSV columns (existing columns unchanged): `timing_signed_s` in `trust_latest.csv` (positive = the public orbit puts the satellite ahead of the operator orbit, i.e. predicts it early; `timing_s` is its absolute value; internal CSV only, withheld from the published CSV, see the public-output policy below) and `env_width_estimated` in `approaches_latest.csv` (True = at least one object's envelope width is an age-bin P90 estimate, not a measured error; False = both objects have a measured error, though the width used can still be the age-bin P90 because each width is max(measured error, P90)). See METHODOLOGY.md. Before comparison, objects with a decay date in the CelesTrak SATCAT are excluded; the count is `n_objects_excluded_decayed` in the summary (existing columns unchanged).

**Public-output policy (from 2026-12-07, about-me #33).** The public site data, the published CSVs and the daily history summaries no longer contain the signed along-track values: `timing_signed_s`, `along_km`, `along_arc_km`, and the columns whose sign stands in for them (`radial_km`, `cross_km`, `da_km`, `motion`). Only unsigned `timing_s` and `err_km` are published. The signed values are still computed and kept in a private record. They are withheld until the pre-registered primary analysis is finished and the owner has recorded approval; release is never automatic by date. `ost/public_guard.py` is an allow-list that stops the build if any other column or key reaches a public file. Files published before this date are not rewritten (git history is kept as is); see `preregistration/DEVIATIONS.md` in the plan record.

### First two days (from `history/`; the live site shows the latest record)
| Date (fetch, UTC) | fetch time UTC | Starlink n | TRUST | DIVERGED+UNUSABLE | error ≥ 25 km | median km | P90 km | ISS km | pairs < 25 km |
|---|---|---|---|---|---|---|---|---|---|
| 2026-11-30 | 14:33 | 11,181 | 55.0% | 16.4% | 14.3% | 3.98 | 30.0 | 1.05 | 6,372 |
| 2026-12-01 | 01:28 | 11,179 | 62.7% | 11.2% | 8.9% | 3.09 | 21.5 | 0.25 | 6,338 |

The numbers move from day to day. The first two fetches were ~11 h apart; about half of the +7.7-point TRUST change is explained by the different age mix (not by a method change, and not by maneuvers — [METHODOLOGY.md §3](METHODOLOGY.md)). "Pairs < 25 km" counts (Starlink, other) **pairs**, not dangerous conjunctions. Days without a run are shown as missing and never interpolated.

### Run it
```bash
python -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
(cd site && npm ci)
scripts/run_daily.sh          # one polite fetch from CelesTrak -> score -> screen -> site
cd site && python3 -m http.server 8765 --bind 127.0.0.1
```
Set `OST_WINDOW_START` (ISO 8601, UTC) to reproduce a past screening window exactly.

Tests (no network): `pip install -r requirements-dev.txt && python -m pytest tests`. Re-run the sensitivity analysis: `OST_RAW=data/raw python scripts/sensitivity.py`.

### Being polite to CelesTrak
- **One fetcher only:** the daily run happens on a single maintainer machine, which pushes the built site to `gh-pages` and the daily summaries to `history/`. The GitHub workflow is a manual fallback and is not scheduled, so CelesTrak is never loaded twice.
- One scheduled fetch per day from a single maintainer machine. **Normally 15 requests per day:** 6 site files (GP `starlink`/`stations`/`visual`/`cosmos-2251-debris`, SupGP `starlink`/`iss`), 6 private comparison files for research (GP `iridium-NEXT`/`oneweb`/`gps-ops`, SupGP `iridium`/`oneweb`/`gps`), 1 SATCAT file, and 2 decay pages for a private re-entry archive. Raw files are never committed.
- Only the documented `gp.php` / `sup-gp.php` endpoints (plus SATCAT and the two decay pages), `FORMAT=csv`, gzip transfer, and an identifying User-Agent.
- **Retries (every box → CelesTrak request):** **HTTP errors (4xx/5xx) and redirects (3xx, never followed) are never retried.** A network error, or an incomplete / broken response body, gets one retry after 60 s, and no more. If the fetch fails, the previous site stays online.
- SATCAT and the two decay pages follow the same rule. Two failures in a row stop that file. Comparison files: the first error that remains stops the rest of those files for the day.
- Upper bound on a bad day: **30 requests** (site 12 + comparison 12 + SATCAT 2 + decay pages 4). On a day the main run fails, a backup machine may fetch the 10 GP/SupGP files (no `visual`, `cosmos-2251-debris` or SATCAT) once each, retrying once after 60 s on a network error only; those files are kept separately and are not used for the site. With the backup, the upper bound is 50.
- The site does not redistribute raw GP / SupGP element sets; globe positions come from a display-only fit.

### Repository layout
| Path | What |
|---|---|
| `ost/` | fetch, scoring, close-approach screen, reports (Python, sgp4 + numpy) |
| `site/` | static site source (three.js globe, esbuild); `build_data.py` packs the data |
| `history/` | one small JSON summary per day (committed); missing days stay missing |
| `tests/` | unit tests + SGP4 verification (no network) |
| `METHODOLOGY.md` | method, thresholds, sensitivity, verification |
| `.github/workflows/daily.yml` | manual fallback build (not scheduled); the site is served from the `gh-pages` branch |
| `.github/workflows/tests.yml` | manual test run; never contacts CelesTrak |

### Data and licences
- Code: MIT ([LICENSE](LICENSE)).
- Orbital data: from CelesTrak; CelesTrak's usage policy applies. See [DATA_NOTICE.md](DATA_NOTICE.md).
- Fonts: SIL Open Font License 1.1 (`site/assets/fonts/OFL.md`). Other components: [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
- How to cite: [CITATION.cff](CITATION.cff).

### Contributing
Issues and pull requests are welcome — especially method reviews, independent re-computations, and corrections. Please read [CONTRIBUTING.md](CONTRIBUTING.md).

### Acknowledgements: how we build on others' work

OpenSatTrust stands on work that other people have shared freely for years. It was built by a non-specialist, with the help of AI tools, and it exists because of their work. Thank you, sincerely.

- **CelesTrak**, maintained by Dr. T.S. Kelso, for the public GP, Supplemental GP (through which the operator ephemerides are distributed) and SATCAT data that every number on this site starts from, and for decades of clear documentation. If you rely on CelesTrak, please follow its [usage policy](https://celestrak.org/usage-policy.php) and consider supporting it.
- **python-sgp4** by Brandon Rhodes (MIT), which reads the OMM data and propagates every orbit we compare. Thank you for keeping this careful, well-tested library available.
- **The SGP4 model itself**: Felix R. Hoots and Ronald L. Roehrich, *Spacetrack Report No. 3* (1980), and David A. Vallado, Paul Crawford, Richard Hujsak and T. S. Kelso, *Revisiting Spacetrack Report #3* (AIAA 2006-6753, 2006), whose reference code and verification cases python-sgp4 builds on, and which our own tests check against.
- **NumPy** (NumPy developers) for the array computations behind the close-approach screen, and **pytest** (pytest-dev) for running our tests.
- **three.js** (mrdoob and contributors), **d3-geo**, **topojson-client** and **world-atlas** (Mike Bostock), **Natural Earth** (Tom Patterson, Nathaniel Vaughn Kelso and contributors), **esbuild** (Evan Wallace), **Playwright** (Microsoft), **Pillow** (Jeffrey A. Clark and contributors), and the authors of the **Shippori Mincho**, **Zen Kaku Gothic New**, **Cormorant Garamond** and **JetBrains Mono** fonts, for the globe and the pages you see.

Licence details for bundled components are in [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md), and data terms are in [DATA_NOTICE.md](DATA_NOTICE.md).

While checking these dependencies, we noticed small edge cases around Alpha-5 catalog numbers in python-sgp4, which have already been raised upstream; they do not affect OpenSatTrust's results. If we can give back even a small test, we would be glad to. With respect and gratitude to everyone who maintains these tools.
