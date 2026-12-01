# OpenSatTrust

**空の地図は、どこまで本当？ — How true is the public map of the sky?**

🌐 **Live site / サイト：<https://daiki-fukuda-space.github.io/opensattrust/>** · Data: [summary.json](https://daiki-fukuda-space.github.io/opensattrust/data/summary.json) · [trust_latest.csv](https://daiki-fukuda-space.github.io/opensattrust/data/trust_latest.csv)

[日本語](#日本語) · [English](#english)

> ⚠️ **Not a collision probability. Not for operational use.** OpenSatTrust is an independent research and education project built only from public data. It is not affiliated with, endorsed by, or speaking for CelesTrak, the U.S. Space Force, SpaceX, NASA, the IAU, or any satellite operator. See [DISCLAIMER.md](DISCLAIMER.md).

---

## 日本語

### これは何？
誰でも使える**公開の軌道データ**（CelesTrak の GP / SGP4）と、**運用者自身が出している軌道**（CelesTrak 経由の Supplemental GP：Starlink は SpaceX、ISS は NASA）を、毎日1回、1機ずつ突き合わせます。

- どの衛星の公開軌道が「そのまま信じてよい」か、「大きくずれている」かを 5段階で示します（TRUST / WATCH / STALE / DIVERGED / UNUSABLE）。
- 公開データだけで計算した「今後24時間の近いすれ違い」に、そのずれの大きさ（誤差の幅）を添えて示します。
- 結果は静的サイト（探検モード / 研究者モード、日本語・英語）と CSV / JSON で公開します。

### 判定のしかた（要約）
| 判定 | 条件（GP と SupGP の3次元距離 = 誤差、GP の古さ = age） |
|---|---|
| UNUSABLE | 誤差 ≥ 100 km |
| DIVERGED | 誤差 ≥ 25 km、または 同じ古さの区分の中央値の5倍以上 かつ ≥ 10 km |
| STALE | age ≥ 2 日 |
| TRUST | 誤差 < 5 km かつ age < 1.5 日 |
| WATCH | 上のどれでもない |

優先順は UNUSABLE ＞ DIVERGED ＞ STALE ＞ WATCH ＞ TRUST。すれ違いの「誤差の幅」は、機体ごとに max(測った誤差, 同じ古さの区分の P90) とし、2機の合計と最接近距離を比べます。

### 最初の2日間の記録（`history/` の要約から。最新はサイトの「毎日の記録」）
| 日付 (取得日 UTC) | Starlink 機数 | TRUST | DIVERGED+UNUSABLE | 誤差 ≥ 25 km | 中央値 km | P90 km | ISS km | 25 km 未満のすれ違い |
|---|---|---|---|---|---|---|---|---|
| 2026-11-30 | 11,181 | 55.0% | 16.4% | 14.3% | 3.98 | 30.0 | 1.05 | 6,372 |
| 2026-12-01 | 11,179 | 52.6% | 13.4% | 10.6% | 4.38 | 26.4 | 0.25 | 6,362 |

1日ごとに数字は動きます。1日分だけで結論を出さないために、毎日同じ方法で記録を続けます（`history/`）。

### 使い方
```bash
python -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
(cd site && npm ci)
scripts/run_daily.sh          # CelesTrak から1日1回だけ取得 → 判定 → サイト生成
cd site && python3 -m http.server 8765 --bind 127.0.0.1
```
再現したいときは `OST_WINDOW_START=2026-12-01T01:28:57+00:00` のように、すれ違い計算の開始時刻を固定できます。

### CelesTrak への配慮
- **取得するのは1か所だけ**：毎日の計算は1台のメンテナ用マシンで行い、完成したサイトを `gh-pages` に、日次の要約を `history/` に送ります。GitHub のワークフローは手動の予備で、定期実行はしません（CelesTrak に二重の負荷をかけないため）。
- 各ファイルは**1日1回だけ**取得（20時間以内の再取得はしない）。生データはコミットしません。
- 公式に文書化された `gp.php` / `sup-gp.php` の CSV 形式だけを使い、gzip 圧縮で取得します。
- **200 以外の応答が1回でも返ったら、その場で全リクエストを止めて失敗**します（再試行しません）。前日のサイトはそのまま残ります。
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

- Every Starlink satellite gets one of five classes — TRUST / WATCH / STALE / DIVERGED / UNUSABLE — telling you whether its public orbit can be taken at face value.
- A public-data-only 24-hour close-approach screen is shown together with an error envelope, so readers can see how much the public miss distance can be trusted.
- Results are published as a static bilingual site (Explore mode and Research mode) plus CSV / JSON downloads.

### Classes (summary)
| Class | Rule (error = 3-D distance between GP and SupGP at the SupGP epoch; age = GP age) |
|---|---|
| UNUSABLE | error ≥ 100 km |
| DIVERGED | error ≥ 25 km, or ≥ 5× the inlier median of the same age bin and ≥ 10 km |
| STALE | age ≥ 2 days |
| TRUST | error < 5 km and age < 1.5 days |
| WATCH | none of the above |

Priority: UNUSABLE > DIVERGED > STALE > WATCH > TRUST. For close approaches, each object's envelope is max(measured error, age-bin inlier P90); the pair's envelope sum is compared with the computed miss distance.

### First two days (from `history/`; the live site shows the latest record)
| Date (fetch, UTC) | Starlink n | TRUST | DIVERGED+UNUSABLE | error ≥ 25 km | median km | P90 km | ISS km | approaches < 25 km |
|---|---|---|---|---|---|---|---|---|
| 2026-11-30 | 11,181 | 55.0% | 16.4% | 14.3% | 3.98 | 30.0 | 1.05 | 6,372 |
| 2026-12-01 | 11,179 | 52.6% | 13.4% | 10.6% | 4.38 | 26.4 | 0.25 | 6,362 |

The numbers move from day to day. Please don't draw conclusions from a single day — the same method is re-run daily and kept in `history/`.

### Run it
```bash
python -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
(cd site && npm ci)
scripts/run_daily.sh          # one polite fetch from CelesTrak -> score -> screen -> site
cd site && python3 -m http.server 8765 --bind 127.0.0.1
```
Set `OST_WINDOW_START` (ISO 8601, UTC) to reproduce a past screening window exactly.

### Being polite to CelesTrak
- **One fetcher only:** the daily run happens on a single maintainer machine, which pushes the built site to `gh-pages` and the daily summaries to `history/`. The GitHub workflow is a manual fallback and is not scheduled, so CelesTrak is never loaded twice.
- Each file is downloaded **at most once per day** (no re-download within 20 h). Raw files are never committed.
- Only the documented `gp.php` / `sup-gp.php` endpoints, `FORMAT=csv`, gzip transfer, and an identifying User-Agent.
- **Any non-200 response stops all requests immediately** — no retries — and the job fails, leaving the previous site online.
- The site does not redistribute raw GP / SupGP element sets; globe positions come from a display-only fit.

### Repository layout
| Path | What |
|---|---|
| `ost/` | fetch, scoring, close-approach screen, reports (Python, sgp4 + numpy) |
| `site/` | static site source (three.js globe, esbuild); `build_data.py` packs the data |
| `history/` | one small JSON summary per day (committed) |
| `.github/workflows/daily.yml` | manual fallback build (not scheduled); the site is served from the `gh-pages` branch |

### Data and licences
- Code: MIT ([LICENSE](LICENSE)).
- Orbital data: from CelesTrak; CelesTrak's usage policy applies. See [DATA_NOTICE.md](DATA_NOTICE.md).
- Fonts: SIL Open Font License 1.1 (`site/assets/fonts/OFL.md`). Other components: [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
- How to cite: [CITATION.cff](CITATION.cff).

### Contributing
Issues and pull requests are welcome — especially method reviews, independent re-computations, and corrections. Please read [CONTRIBUTING.md](CONTRIBUTING.md).

*Acknowledgement: orbital data courtesy of CelesTrak (celestrak.org), maintained by Dr. T.S. Kelso. Operator ephemerides are distributed by CelesTrak as Supplemental GP. If you use CelesTrak data heavily, please consider supporting it.*
