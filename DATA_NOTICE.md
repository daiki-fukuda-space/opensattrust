# Data notice / データについて

## English

**Source.** All orbital inputs come from [CelesTrak](https://celestrak.org), maintained by Dr. T.S. Kelso:
- GP element sets (OMM, `FORMAT=csv`) — `https://celestrak.org/NORAD/elements/gp.php?GROUP=<group>&FORMAT=csv`
  for the groups `starlink`, `stations`, `visual`, `cosmos-2251-debris`.
- Supplemental GP (SupGP) — `https://celestrak.org/NORAD/elements/supplemental/sup-gp.php?FILE=<file>&FORMAT=csv`
  for `starlink` (derived from SpaceX ephemerides) and `iss` (derived from NASA ephemerides).
- SATCAT (satellite catalog) — `https://celestrak.org/pub/satcat.csv`, used only to exclude objects
  that already have a `DECAY_DATE` before comparison. Fetched at most once per day.

**Terms.** Use of CelesTrak data is subject to CelesTrak's own policies, in particular the
[usage policy](https://celestrak.org/usage-policy.php) and the documentation for
[GP data](https://celestrak.org/NORAD/documentation/gp-data-formats.php) and
[SupGP queries](https://celestrak.org/NORAD/documentation/sup-gp-queries.php).
GP data distributed by CelesTrak originate from the U.S. Space Force catalogue; operator ephemerides originate from
the operators. At the time of writing (checked 2026-12-01) we did not find an explicit redistribution licence or a
required attribution string on those pages, so this project:
- **does not commit or redistribute raw GP / SupGP element sets or the SATCAT file** (they are fetched once per day and cached privately);
- publishes only **derived results** (per-object error distances, classes, close-approach summaries) and a
  **display-only orbit fit** used to draw the globe, which is not suitable for any analysis;
- credits the source as: *"Orbital data: CelesTrak (celestrak.org). Operator ephemerides via CelesTrak Supplemental GP
  (SpaceX for Starlink; NASA for the ISS)."*

If you reuse the derived files, please keep that credit and check CelesTrak's current terms yourself. The MIT licence
in this repository does **not** grant any rights in third-party data. If a data provider asks us to change how we use
or present their data, we will.

**Fetch etiquette.** One download per file per day, gzip, CSV, identifying User-Agent, documented endpoints only.
For GP/SupGP, stop on any non-200 response (see `ost/fetch.py`). A SATCAT failure is a warning only and does not stop the daily run.

**Derived outputs published by the site** (`site/data/`): `summary.json`, `trust_latest.csv`,
`approaches_summary.json`, `approaches_latest.csv`. Local file paths are removed.

## 日本語

**出典**：軌道データはすべて [CelesTrak](https://celestrak.org)（Dr. T.S. Kelso 運営）から取得しています。GP（`starlink` / `stations` / `visual` / `cosmos-2251-debris`）と Supplemental GP（`starlink` = SpaceX の軌道から作成、`iss` = NASA の軌道から作成）、および比較前の落下済み除外に使う衛星台帳 SATCAT（`https://celestrak.org/pub/satcat.csv`）です。

**条件**：CelesTrak のデータの利用には、CelesTrak 自身の[利用方針](https://celestrak.org/usage-policy.php)などが適用されます。2026-12-01 時点で、明示的な再配布ライセンスや必須の表記文は見つからなかったため、このプロジェクトでは：
- **生の GP / SupGP 要素と SATCAT ファイルはコミットも再配布もしません**（1日1回取得し、非公開のキャッシュにだけ置きます）。
- 公開するのは**計算結果**（機体ごとの誤差、判定、すれ違いの要約）と、地球儀を描くための**表示用の近似軌道**だけです（解析には使えません）。
- 出典を「Orbital data: CelesTrak (celestrak.org). Operator ephemerides via CelesTrak Supplemental GP (SpaceX for Starlink; NASA for the ISS).」と表記します。

このリポジトリの MIT ライセンスは、第三者のデータに対する権利を与えるものではありません。データ提供者から使い方や見せ方の変更を求められた場合は、それに従います。
