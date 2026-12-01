# Contributing / 貢献のしかた

**Welcome:** method reviews, independent re-computations, bug reports, translations, accessibility fixes.
**歓迎：** 方法のレビュー、独立した再計算、バグ報告、翻訳、アクセシビリティの改善。

Ground rules / ルール
1. Keep CelesTrak load minimal: never add requests, endpoints or retries to `ost/fetch.py` without discussion.
   CelesTrak への負荷を増やす変更（取得回数・エンドポイント・再試行の追加）は、必ず事前に相談してください。
2. Never commit raw GP / SupGP files. 生データはコミットしないでください。
3. Every number shown on the site must come from the generated data files. サイトの数字は必ず生成データから。
4. Wording must not imply a collision probability or operational use. 衝突確率や運用利用を思わせる表現は使いません。
5. Public data only. 公開データ以外は使いません。

Run `scripts/run_daily.sh` locally (or use `OST_WINDOW_START` to reproduce a past day) and describe what changed in numbers.
