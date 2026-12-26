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
- **does not commit or redistribute raw GP / SupGP element sets or the SATCAT file** (they are fetched about once per day and cached privately; see *Fetch etiquette*);
- publishes only **derived results** (per-object error distances, classes, close-approach summaries) and a
  **display-only orbit fit** used to draw the globe, which is not suitable for any analysis;
- credits the source as (same text as the site footer): *"Orbital data: CelesTrak GP and Supplemental GP (celestrak.org).
  Starlink operator ephemerides originate from SpaceX's public repository and are fitted to SGP4 by CelesTrak."*

If you reuse the derived files, please keep that credit and check CelesTrak's current terms yourself. The MIT licence
in this repository does **not** grant any rights in third-party data. If a data provider asks us to change how we use
or present their data, we will.

**Fetch etiquette.** Documented endpoints only, `FORMAT=csv`, gzip where offered, and a User-Agent that names the
project (it does not yet carry a contact address). One maintainer machine runs one scheduled fetch per day. **Normally 15
requests per day:**
- 6 site files: GP `starlink`, `stations`, `visual`, `cosmos-2251-debris`; SupGP `starlink`, `iss`;
- 6 comparison files (private research use, not published): GP `iridium-NEXT`, `oneweb`, `gps-ops`; SupGP `iridium`, `oneweb`, `gps`;
- 1 SATCAT file, at most once per local day (cached);
- 2 decay pages for a private re-entry archive (`table-last.php?SPECIAL=impending`, `decayed-with-last.php?FORMAT=csv`).

**Retries** (one rule for every box → CelesTrak request: GP, SupGP, SATCAT and the decay pages).
- **HTTP errors (4xx/5xx) and redirects (3xx, never followed) are never retried.**
- **A network error, or an incomplete / broken response body, gets one retry after 60 s**, and no more.
- Comparison files: the first error that remains stops the rest of those files for the day.
- SATCAT and the two decay pages follow the same rule: no retry on HTTP errors or redirects; one retry after 60 s on a network error or a broken body; a second failure in a row stops.
- Two failures in a row stop that file.
- **Upper bound on a bad day: 30 requests** (site 12 + comparison 12 + SATCAT 2 + decay pages 4). On a day the main run fails, a backup machine may fetch the 10 GP/SupGP files (no `visual`, no `cosmos-2251-debris`, no SATCAT) once each, with one retry after 60 s on a network error and none on an HTTP error; those files are kept separately. With the backup, the upper bound is 50.

Note: the code in this repository (`ost/fetch.py`, used by `scripts/run_daily.sh` and the manual workflow) makes one attempt per call and never retries; it is not the daily production fetch.

A SATCAT failure is a warning only and does not stop the daily run.

**Derived outputs published by the site** (`site/data/`): `summary.json`, `trust_latest.csv`,
`approaches_summary.json`, `approaches_latest.csv`. Local file paths are removed.

## 日本語

**出典**：軌道データはすべて [CelesTrak](https://celestrak.org)（Dr. T.S. Kelso 運営）から取得しています。GP（`starlink` / `stations` / `visual` / `cosmos-2251-debris`）と Supplemental GP（`starlink` = SpaceX の軌道から作成、`iss` = NASA の軌道から作成）、および比較前の落下済み除外に使う衛星台帳 SATCAT（`https://celestrak.org/pub/satcat.csv`）です。

**条件**：CelesTrak のデータの利用には、CelesTrak 自身の[利用方針](https://celestrak.org/usage-policy.php)などが適用されます。2026-12-01 時点で、明示的な再配布ライセンスや必須の表記文は見つからなかったため、このプロジェクトでは：
- **生の GP / SupGP 要素と SATCAT ファイルはコミットも再配布もしません**（おおむね1日1回取得し、非公開のキャッシュにだけ置きます。取得の詳細は下の「取得の頻度と再試行」）。
- 公開するのは**計算結果**（機体ごとの誤差、判定、すれ違いの要約）と、地球儀を描くための**表示用の近似軌道**だけです（解析には使えません）。
- 出典は、サイトのフッターと同じ文で表記します：「データ出典：CelesTrak GP と Supplemental GP（celestrak.org）。Starlinkの運用者エフェメリスはSpaceXの公開リポジトリ由来で、CelesTrakがSGP4にあてはめたもの。」

このリポジトリの MIT ライセンスは、第三者のデータに対する権利を与えるものではありません。データ提供者から使い方や見せ方の変更を求められた場合は、それに従います。

**取得の頻度と再試行**：公式に文書化された取得先だけを使い、User-Agent にはプロジェクト名を入れています（連絡先はまだ入っていません）。メンテナ用の1台が、1日1回の定時で取得します。**通常は1日15リクエスト**です。
- サイト用6ファイル：GP（`starlink` / `stations` / `visual` / `cosmos-2251-debris`）と SupGP（`starlink` / `iss`）。
- 比較用6ファイル（研究用の非公開）：GP（`iridium-NEXT` / `oneweb` / `gps-ops`）と SupGP（`iridium` / `oneweb` / `gps`）。
- SATCAT 1ファイル（1日1回まで、キャッシュを使う）。
- 非公開の再突入アーカイブ用に、落下情報のページ2つ（`table-last.php?SPECIAL=impending`、`decayed-with-last.php?FORMAT=csv`）。

再試行（box から CelesTrak へのすべての取得で同じ決まり：GP・SupGP・SATCAT・落下情報のページ）：
- **HTTP エラー（4xx/5xx）とリダイレクト（3xx。追いかけません）では取り直しません。**
- **通信エラー、または応答が途中で切れた・壊れていたときに限り、60秒あけて1回だけ取り直します**（それ以上は取り直しません）。
- 比較用：それでも残ったエラーが出たら、その日の残りの比較用の取得は止めます。
- SATCAT と落下情報の2ページも同じ決まりです：HTTP エラー・リダイレクトでは取り直さず、通信エラーや壊れた応答のときだけ60秒後に1回取り直し、2回続けて失敗したら止めます。
- 2回続けて失敗したら、そのファイルは止めます。
- **失敗が重なった日の上限は30リクエスト**（サイト用12＋比較用12＋SATCAT 2＋落下情報4）です。メイン実行が失敗した日は、予備のマシンが GP / SupGP の10ファイル（`visual`・`cosmos-2251-debris`・SATCAT は除く）を1回ずつ取ることがあります。通信エラーのときだけ60秒あけて1回取り直し、HTTP エラーでは取り直しません。取得したファイルは別に保管します。予備まで含めた上限は50リクエストです。

補足：このリポジトリのコード（`ost/fetch.py`。`scripts/run_daily.sh` と手動ワークフローで使用）は1回の呼び出しで1回だけ試し、再試行しません。毎日の本番の取得ではありません。
