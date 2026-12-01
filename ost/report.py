"""Write a bilingual Markdown report and a simple visual HTML page from summary.json + CSV."""
import csv, html, json, os, sys
try:  # package style (python -m ost.report) or plain script
    from .common import DATA, REPORTS, analogy, LEO_KM_PER_S
except ImportError:
    from common import DATA, REPORTS, analogy, LEO_KM_PER_S

SUMMARY = os.path.join(DATA, "summary.json")
CSV_PATH = os.path.join(DATA, "trust_latest.csv")
OUT_MD = os.path.join(REPORTS, "latest.md")
OUT_HTML = os.path.join(REPORTS, "index.html")

GRADE_JA = {
    "TRUST": "使える",
    "WATCH": "注意",
    "STALE": "古い",
    "DIVERGED": "大きくずれ",
    "UNUSABLE": "使えない",
}
GRADE_ORDER = ["TRUST", "WATCH", "STALE", "DIVERGED", "UNUSABLE"]
GRADE_COLOR = {
    "TRUST": "#1a7f4c",
    "WATCH": "#c48a00",
    "STALE": "#667085",
    "DIVERGED": "#d9480f",
    "UNUSABLE": "#8b1a1a",
}


def load():
    with open(SUMMARY, encoding="utf-8") as f:
        summary = json.load(f)
    rows = []
    with open(CSV_PATH, encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    for r in rows:
        r["err_km"] = float(r["err_km"])
        r["age_days"] = float(r["age_days"])
        r["along_km"] = float(r["along_km"])
        r["timing_s"] = float(r["timing_s"])
        r["dtc"] = r["dtc"].lower() == "true"
        r["six_digit"] = r["six_digit"].lower() == "true"
        r["norad"] = int(r["norad"])
    return summary, rows


def pct(part, whole):
    if not whole:
        return 0.0
    return 100.0 * part / whole


def bar_counts(grades, n):
    return [(g, grades.get(g, 0), pct(grades.get(g, 0), n)) for g in GRADE_ORDER]


def md_table(rows, cols):
    head = "| " + " | ".join(c[0] for c in cols) + " |"
    sep = "|" + "|".join("---" for _ in cols) + "|"
    body = []
    for r in rows:
        body.append("| " + " | ".join(str(c[1](r)) for c in cols) + " |")
    return "\n".join([head, sep] + body)


def write_md(s, rows):
    st = s["starlink"]
    n = st["n"]
    g = st["grades"]
    trust_n = g.get("TRUST", 0)
    bad_n = g.get("DIVERGED", 0) + g.get("UNUSABLE", 0)
    dtc = s["starlink_dtc"]
    dtc_bad = s["n_dtc_bad"]
    max_km = st["max_km"]
    max_name = st["max_name"]
    max_t = next((float(r["timing_s"]) for r in rows if r["name"] == max_name), max_km / LEO_KM_PER_S)
    ana_ja = analogy(max_km, "ja")
    ana_en = analogy(max_km, "en")
    fetched = s["snapshots"]["sup_snapshots"]
    fetched_s = ", ".join(f"{x['name']} {x['fetched_utc']}" for x in fetched)

    lines = []
    lines.append("# OpenSatTrust — 今日、この衛星の公開軌道を信じていい？")
    lines.append("# OpenSatTrust — Can you trust this satellite's public orbit today?")
    lines.append("")
    lines.append(f"生成 / Generated: {s['generated_jst']}（データ取得 / snapshots: {fetched_s}）")
    lines.append("")
    lines.append(f"**結論 / Verdict:** Starlink {n:,}機のうち、公開GPを「使える（TRUST）」と判定できたのは **{trust_n:,}機（{pct(trust_n, n):.1f}%）**。一方、**{bad_n:,}機（{pct(bad_n, n):.1f}%）** は公開軌道が運用者の軌道から25km以上ずれていて、「大きくずれ / 使えない」です。")
    lines.append("")
    lines.append(f"Of {n:,} Starlink satellites compared, **{trust_n:,} ({pct(trust_n, n):.1f}%)** graded TRUST. **{bad_n:,} ({pct(bad_n, n):.1f}%)** diverged by 25 km or more from the operator orbit (DIVERGED or UNUSABLE).")
    lines.append("")
    lines.append(f"**いちばん大きいずれ / Largest miss:** {max_name} が **{max_km:,.1f} km**（だいたい{ana_ja} / roughly {ana_en}）。通過時刻に直すと約 **{max_t:.0f} 秒** のずれです（進行方向のずれ÷軌道速度。3次元の距離ではありません）/ about **{max_t:.0f} s** of timing error (along-track arc ÷ orbital speed).")
    lines.append("")
    if dtc.get("n"):
        lines.append(f"**スマホ直結（Direct to Cell, [DTC]）:** {dtc['n']:,}機中、大きくずれまたは使えないのは **{dtc_bad:,}機**。中央値 {dtc['p50_km']} km、最大 {dtc['max_km']} km（{dtc['max_name']}）。")
        lines.append(f"**Direct-to-Cell ([DTC]):** {dtc_bad:,} of {dtc['n']:,} graded DIVERGED or UNUSABLE. Median {dtc['p50_km']} km, max {dtc['max_km']} km ({dtc['max_name']}).")
        lines.append("")

    lines.append("## 判定の内訳 / Grade breakdown（Starlink）")
    lines.append("")
    lines.append("| 判定 Grade | 意味 Meaning | 機数 n | 割合 Share |")
    lines.append("|---|---|---:|---:|")
    meanings = {
        "TRUST": "ずれ5km未満、データは1.5日より新しい / error < 5 km and data younger than 1.5 days",
        "WATCH": "すぐ使ってよいとは言い切れない / use with caution",
        "STALE": "公開データが2日以上前 / public GP is 2+ days old",
        "DIVERGED": "ずれ25km以上、または同年代のふつうのずれの5倍以上 / error ≥ 25 km, or ≥ 5× typical for its age",
        "UNUSABLE": "ずれ100km以上。接近や通過時刻の計算に使わない / error ≥ 100 km; do not use for timing or close approaches",
    }
    for grade, count, share in bar_counts(g, n):
        lines.append(f"| {GRADE_JA[grade]} / {grade} | {meanings[grade]} | {count:,} | {share:.1f}% |")
    lines.append("")

    lines.append("## 数字の要約 / Summary numbers")
    lines.append("")
    lines.append("| 対象 Group | 機数 n | 中央値 Median (km) | 90% (km) | 99% (km) | 最大 Max (km) |")
    lines.append("|---|---:|---:|---:|---:|---:|")
    for key, label in (
        ("starlink", "Starlink 全体 / all"),
        ("starlink_dtc", "うちスマホ直結 / Direct-to-Cell"),
        ("six_digit", "6桁カタログ番号 / 6-digit catalog IDs"),
        ("station", "宇宙ステーション / space stations"),
    ):
        block = s.get(key) or {}
        if not block.get("n"):
            continue
        lines.append(
            f"| {label} | {block['n']:,} | {block['p50_km']} | {block['p90_km']} | {block['p99_km']} | {block['max_km']} |"
        )
    lines.append("")

    lines.append("## データの古さごとの「ふつうのずれ」 / Typical error by age of the public orbit")
    lines.append("")
    lines.append("25km未満の機体だけから出した目安です（大きな外れ値は入れません）。 / Envelope from objects under 25 km only (outliers excluded).")
    lines.append("")
    lines.append("| 公開データの古さ Age | 件数（25km未満） n | 中央値 P50 (km) | 90% (km) |")
    lines.append("|---|---:|---:|---:|")
    env = s.get("envelope_inliers_err_lt_25km") or {}
    for label, ev in env.items():
        if not ev or not ev.get("n_inliers"):
            continue
        lines.append(f"| {label} | {ev['n_inliers']:,} | {ev['p50_km']} | {ev['p90_km']} |")
    lines.append("")

    worst = [r for r in rows if r["grade"] in ("DIVERGED", "UNUSABLE")][:20]
    lines.append("## ずれの大きい20機 / 20 largest misses")
    lines.append("")
    cols = [
        ("名前 Name", lambda r: r["name"]),
        ("番号 NORAD", lambda r: r["norad"]),
        ("判定 Grade", lambda r: f"{GRADE_JA.get(r['grade'], r['grade'])} / {r['grade']}"),
        ("ずれ km", lambda r: f"{r['err_km']:.1f}"),
        ("進行方向 Along (km)", lambda r: f"{r['along_km']:.1f}"),
        ("古さ Age (d)", lambda r: f"{r['age_days']:.2f}"),
        ("時刻ずれ ≈s", lambda r: f"{r['timing_s']:.0f}"),
        ("DTC", lambda r: "yes" if r["dtc"] else ""),
    ]
    lines.append(md_table(worst, cols))
    lines.append("")

    lines.append("## 読み方と限界 / How to read this, and limits")
    lines.append("")
    lines.append("- **「正解」は測った位置ではありません。** 運用者（StarlinkはSpaceX、ISSはNASA）が公開し、CelesTrakがSGP4用に直した軌道（SupGP）を、その時刻の位置として使っています。")
    lines.append("- **\"Truth\" is not a measured position.** It is the operator-published orbit (SpaceX for Starlink, NASA for ISS) fitted to SGP4 by CelesTrak (SupGP), evaluated at that element's epoch.")
    lines.append("- 大きくずれる理由の多くは、衛星がエンジンで軌道を変えたあとに、公開GPがまだ追いついていないことです。ただしこのしくみは「軌道変更した」とは断言しません。")
    lines.append("- Large misses often mean the satellite maneuvered and the public GP has not caught up. This tool does **not** assert that a maneuver occurred.")
    lines.append("- 衝突を避ける判断には使わないでください。誤差の共分散も衝突確率も出していません。")
    lines.append("- **Not for operational collision avoidance.** No covariance and no collision probability are produced.")
    lines.append("- 個人の研究です。SpaceX、NASA、CelesTrak、雇用主のいずれの公式見解でもありません。")
    lines.append("- Personal research, unaffiliated with SpaceX, NASA, CelesTrak, or any employer.")
    lines.append("")
    lines.append("データ / Data: CelesTrak GP & Supplemental GP (https://celestrak.org). 方法 / Method: 公開GPをSGP4でSupGPの時刻まで進めて、TEME座標の3次元距離を測る。")
    lines.append("")

    os.makedirs(REPORTS, exist_ok=True)
    with open(OUT_MD, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    print(f"wrote {OUT_MD}")


def write_html(s, rows):
    st = s["starlink"]
    n = st["n"]
    g = st["grades"]
    trust_n = g.get("TRUST", 0)
    bad_n = g.get("DIVERGED", 0) + g.get("UNUSABLE", 0)
    dtc = s["starlink_dtc"]
    max_km = st["max_km"]
    max_t = next((float(r["timing_s"]) for r in rows if r["name"] == st["max_name"]), max_km / LEO_KM_PER_S)
    ana_ja = analogy(max_km, "ja")
    ana_en = analogy(max_km, "en")

    # stacked bar
    segs = []
    for grade, count, share in bar_counts(g, n):
        if count <= 0:
            continue
        segs.append(
            f'<span class="seg {grade.lower()}" style="width:{share:.3f}%;background:{GRADE_COLOR[grade]}" '
            f'title="{grade}: {count} ({share:.1f}%)"></span>'
        )
    legend = "".join(
        f'<li><i style="background:{GRADE_COLOR[gname]}"></i>'
        f'<span class="ja">{GRADE_JA[gname]}</span><span class="en">{gname}</span> {g.get(gname, 0):,}</li>'
        for gname in GRADE_ORDER
    )

    worst = [r for r in rows if r["grade"] in ("DIVERGED", "UNUSABLE")][:20]
    def cells(r):
        dtc_m = "DTC" if r["dtc"] else ""
        six = "6桁" if r["six_digit"] else ""
        tags = " ".join(x for x in (dtc_m, six) if x)
        return (
            f"<tr class='{r['grade'].lower()}'>"
            f"<td>{html.escape(r['name'])}</td>"
            f"<td>{r['norad']}</td>"
            f"<td><span class='pill'>{GRADE_JA.get(r['grade'])} / {r['grade']}</span></td>"
            f"<td class='num'>{r['err_km']:,.1f}</td>"
            f"<td class='num'>{r['along_km']:,.1f}</td>"
            f"<td class='num'>{r['age_days']:.2f}</td>"
            f"<td class='num'>{r['timing_s']:.0f}</td>"
            f"<td>{tags}</td>"
            f"</tr>"
        )

    env_rows = []
    for label, ev in (s.get("envelope_inliers_err_lt_25km") or {}).items():
        if ev and ev.get("n_inliers"):
            env_rows.append(
                f"<tr><td>{html.escape(label)}</td><td class='num'>{ev['n_inliers']:,}</td>"
                f"<td class='num'>{ev['p50_km']}</td><td class='num'>{ev['p90_km']}</td></tr>"
            )

    group_rows = []
    for key, ja, en in (
        ("starlink", "Starlink 全体", "All Starlink"),
        ("starlink_dtc", "スマホ直結 (DTC)", "Direct-to-Cell"),
        ("six_digit", "6桁カタログ番号", "6-digit catalog IDs"),
        ("station", "宇宙ステーション", "Space stations"),
    ):
        b = s.get(key) or {}
        if not b.get("n"):
            continue
        group_rows.append(
            f"<tr><td><span class='ja'>{ja}</span><span class='en'>{en}</span></td>"
            f"<td class='num'>{b['n']:,}</td><td class='num'>{b['p50_km']}</td>"
            f"<td class='num'>{b['p90_km']}</td><td class='num'>{b['p99_km']}</td>"
            f"<td class='num'>{b['max_km']}</td></tr>"
        )

    page = f"""<!DOCTYPE html>
<html lang="ja">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>OpenSatTrust — 今日、この衛星の公開軌道を信じていい？</title>
<style>
:root {{ --bg:#f7f4ee; --ink:#1c1915; --card:#fff; --line:#e6dfd2; --muted:#6b6458; }}
* {{ box-sizing:border-box; }}
body {{ margin:0; font-family:"IBM Plex Sans","Noto Sans JP",system-ui,sans-serif; background:var(--bg); color:var(--ink); line-height:1.55; }}
header {{ padding:1.2rem 1.2rem 0; display:flex; justify-content:space-between; align-items:flex-start; gap:1rem; flex-wrap:wrap; }}
h1 {{ font-size:1.45rem; margin:0 0 .3rem; letter-spacing:-0.02em; }}
.sub {{ color:var(--muted); font-size:.9rem; margin:0; }}
.lang {{ display:flex; gap:.3rem; }}
.lang button {{ border:1px solid var(--line); background:#fff; padding:.25rem .7rem; border-radius:999px; cursor:pointer; font:inherit; }}
.lang button[aria-pressed="true"] {{ background:#1c1915; color:#fff; border-color:#1c1915; }}
main {{ max-width:980px; margin:0 auto; padding:1rem 1.2rem 3rem; }}
.hero {{ background:var(--card); border:1px solid var(--line); border-radius:16px; padding:1.2rem 1.3rem; margin:1rem 0; }}
.kicker {{ font-size:.8rem; letter-spacing:.08em; text-transform:uppercase; color:var(--muted); margin:0 0 .4rem; }}
.verdict {{ font-size:1.35rem; font-weight:700; margin:0 0 .6rem; }}
.metrics {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(140px,1fr)); gap:.7rem; margin:1rem 0; }}
.metric {{ background:var(--card); border:1px solid var(--line); border-radius:12px; padding:.8rem .9rem; }}
.metric b {{ display:block; font-size:1.4rem; }}
.metric span {{ color:var(--muted); font-size:.8rem; }}
.bar {{ display:flex; height:18px; border-radius:999px; overflow:hidden; background:#e8e2d6; }}
.bar .seg {{ display:block; height:100%; }}
.legend {{ display:flex; flex-wrap:wrap; gap:.2rem 1rem; list-style:none; padding:0; margin:.6rem 0 0; font-size:.85rem; }}
.legend i {{ display:inline-block; width:.7rem; height:.7rem; border-radius:50%; margin-right:.35rem; vertical-align:middle; }}
table {{ width:100%; border-collapse:collapse; background:var(--card); border-radius:12px; overflow:hidden; font-size:.88rem; }}
th,td {{ padding:.45rem .55rem; border-bottom:1px solid var(--line); text-align:left; }}
th {{ font-size:.75rem; color:var(--muted); font-weight:600; }}
td.num, th.num {{ text-align:right; font-variant-numeric:tabular-nums; }}
tr.unusable td, tr.diverged td {{ }}
.pill {{ font-size:.75rem; font-weight:600; }}
tr.unusable .pill {{ color:#8b1a1a; }}
tr.diverged .pill {{ color:#d9480f; }}
section {{ margin:1.6rem 0; }}
h2 {{ font-size:1.1rem; margin:0 0 .6rem; }}
.note {{ color:var(--muted); font-size:.88rem; }}
footer {{ color:var(--muted); font-size:.8rem; margin-top:2rem; }}
html[lang="en"] .ja, html[lang="ja"] .en {{ display:none; }}
</style>
</head>
<body>
<header>
  <div>
    <p class="kicker">OpenSatTrust</p>
    <h1><span class="ja">今日、この衛星の公開軌道を信じていい？</span><span class="en">Can you trust this satellite's public orbit today?</span></h1>
    <p class="sub">{html.escape(s['generated_jst'])}</p>
  </div>
  <div class="lang" role="group" aria-label="Language">
    <button id="btn-ja" aria-pressed="true">日本語</button>
    <button id="btn-en" aria-pressed="false">English</button>
  </div>
</header>
<main>
  <div class="hero">
    <p class="verdict ja">Starlink {n:,}機のうち、<em>使える</em>のは {trust_n:,}機（{pct(trust_n,n):.1f}%）。<em>大きくずれ / 使えない</em>のは {bad_n:,}機（{pct(bad_n,n):.1f}%）。</p>
    <p class="verdict en">Of {n:,} Starlink satellites, {trust_n:,} ({pct(trust_n,n):.1f}%) grade TRUST. {bad_n:,} ({pct(bad_n,n):.1f}%) are DIVERGED or UNUSABLE (25 km+ off the operator orbit).</p>
    <p class="note ja">いちばん大きいずれは {html.escape(st['max_name'])} の <strong>{max_km:,.1f} km</strong>（だいたい{html.escape(ana_ja)}）。通過時刻にすると約 {max_t:.0f} 秒です（進行方向のずれ÷軌道速度）。</p>
    <p class="note en">Largest miss: {html.escape(st['max_name'])} at <strong>{max_km:,.1f} km</strong> (roughly {html.escape(ana_en)}), about {max_t:.0f} seconds of timing error (along-track arc ÷ orbital speed).</p>
    <div class="bar" aria-hidden="true">{''.join(segs)}</div>
    <ul class="legend">{legend}</ul>
  </div>

  <div class="metrics">
    <div class="metric"><b>{st['p50_km']} km</b><span class="ja">Starlink 中央値のずれ</span><span class="en">Starlink median miss</span></div>
    <div class="metric"><b>{st['p90_km']} km</b><span class="ja">90%はこの中に</span><span class="en">90th percentile</span></div>
    <div class="metric"><b>{s['n_dtc_bad']:,} / {dtc.get('n',0):,}</b><span class="ja">スマホ直結で大きくずれ</span><span class="en">DTC sats diverged / unusable</span></div>
    <div class="metric"><b>{s['six_digit'].get('n',0):,}</b><span class="ja">6桁番号の比較数</span><span class="en">6-digit IDs compared</span></div>
  </div>

  <section>
    <h2><span class="ja">グループごとのずれ</span><span class="en">Error by group</span></h2>
    <table>
      <thead><tr>
        <th><span class="ja">対象</span><span class="en">Group</span></th>
        <th class="num">n</th>
        <th class="num"><span class="ja">中央値 km</span><span class="en">Median km</span></th>
        <th class="num">90%</th><th class="num">99%</th>
        <th class="num"><span class="ja">最大 km</span><span class="en">Max km</span></th>
      </tr></thead>
      <tbody>
        {''.join(group_rows)}
      </tbody>
    </table>
  </section>

  <section>
    <h2><span class="ja">公開データが古くなると、ふつうどれくらいずれる？</span><span class="en">Typical error as the public orbit ages</span></h2>
    <p class="note ja">25km未満の機体だけから出した目安です。</p>
    <p class="note en">Envelope from objects under 25 km only.</p>
    <table>
      <thead><tr>
        <th><span class="ja">古さ</span><span class="en">Age</span></th>
        <th class="num">n</th>
        <th class="num">P50 km</th>
        <th class="num">P90 km</th>
      </tr></thead>
      <tbody>
        {''.join(env_rows)}
      </tbody>
    </table>
  </section>

  <section>
    <h2><span class="ja">ずれの大きい20機</span><span class="en">20 largest misses</span></h2>
    <table>
      <thead><tr>
        <th><span class="ja">名前</span><span class="en">Name</span></th>
        <th>NORAD</th>
        <th><span class="ja">判定</span><span class="en">Grade</span></th>
        <th class="num">km</th>
        <th class="num"><span class="ja">進行方向</span><span class="en">Along</span></th>
        <th class="num"><span class="ja">古さ(日)</span><span class="en">Age (d)</span></th>
        <th class="num">≈s</th>
        <th></th>
      </tr></thead>
      <tbody>
        {''.join(cells(r) for r in worst)}
      </tbody>
    </table>
  </section>

  <section>
    <h2><span class="ja">読み方と限界</span><span class="en">How to read this, and limits</span></h2>
    <p class="note ja">「正解」は測った位置ではありません。運用者（StarlinkはSpaceX、ISSはNASA）が公開し、CelesTrakがSGP4用に直した軌道を、その時刻の位置として使っています。大きくずれる理由の多くは軌道変更のあと公開データが追いついていないことですが、このしくみは「軌道変更した」とは断言しません。衝突回避の判断には使わないでください。個人の研究であり、SpaceX、NASA、CelesTrak、雇用主のいずれの公式見解でもありません。</p>
    <p class="note en">"Truth" is not a measured position — it is the operator-published orbit (SpaceX for Starlink, NASA for ISS) fitted to SGP4 by CelesTrak, at that element's epoch. Large misses often mean a maneuver the public GP has not caught up with; this tool does not assert that a maneuver occurred. Not for operational collision avoidance. Personal research, unaffiliated with SpaceX, NASA, CelesTrak, or any employer.</p>
  </section>

  <footer>
    Data: CelesTrak GP &amp; Supplemental GP (<a href="https://celestrak.org">celestrak.org</a>).
    Method: propagate public GP with SGP4 to the SupGP epoch; compare TEME positions.
  </footer>
</main>
<script>
function setLang(lang){{
  document.documentElement.lang = lang;
  document.getElementById('btn-ja').setAttribute('aria-pressed', lang==='ja' ? 'true':'false');
  document.getElementById('btn-en').setAttribute('aria-pressed', lang==='en' ? 'true':'false');
  try {{ localStorage.setItem('ost-lang', lang); }} catch(e) {{}}
}}
document.getElementById('btn-ja').onclick=()=>setLang('ja');
document.getElementById('btn-en').onclick=()=>setLang('en');
try {{ const v=localStorage.getItem('ost-lang'); if(v==='en') setLang('en'); }} catch(e) {{}}
</script>
</body>
</html>
"""
    with open(OUT_HTML, "w", encoding="utf-8") as f:
        f.write(page)
    print(f"wrote {OUT_HTML}")


def main():
    s, rows = load()
    write_md(s, rows)
    write_html(s, rows)
    return 0


if __name__ == "__main__":
    sys.exit(main())
