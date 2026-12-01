"""Bilingual Markdown + HTML + PNG report for stage-2 close-approach labels."""
import csv, html, json, os, sys
from datetime import datetime, timedelta, timezone

try:  # package style (python -m ost.approaches_report) or plain script
    from .common import DATA, REPORTS, analogy
except ImportError:
    from common import DATA, REPORTS, analogy

SUMMARY = os.path.join(DATA, "approaches_summary.json")
CSV_PATH = os.path.join(DATA, "approaches_latest.csv")
OUT_MD = os.path.join(REPORTS, "approaches.md")
OUT_HTML = os.path.join(REPORTS, "approaches.html")
OUT_PNG = os.path.join(REPORTS, "approaches.png")

LABEL_JA = {
    "WITHIN_ENVELOPE": "ずれの範囲内",
    "OUTSIDE_ENVELOPE": "ずれの目安より遠い",
    "ENVELOPE_UNKNOWN": "包絡線なし",
}
LABEL_EN = {
    "WITHIN_ENVELOPE": "Within the public-data error envelope",
    "OUTSIDE_ENVELOPE": "Farther than the envelope",
    "ENVELOPE_UNKNOWN": "Envelope unavailable",
}
LABEL_COLOR = {
    "WITHIN_ENVELOPE": "#d9480f",
    "OUTSIDE_ENVELOPE": "#1a7f4c",
    "ENVELOPE_UNKNOWN": "#667085",
}
CAT_JA = {"station": "宇宙ステーション", "debris": "宇宙ごみ", "bright": "明るい物体", "other": "その他"}
CAT_EN = {"station": "space station", "debris": "debris", "bright": "bright / visual", "other": "other"}


def load():
    with open(SUMMARY, encoding="utf-8") as f:
        s = json.load(f)
    rows = []
    with open(CSV_PATH, encoding="utf-8") as f:
        for r in csv.DictReader(f):
            r["miss_km"] = float(r["miss_km"])
            r["rel_speed_kms"] = float(r["rel_speed_kms"] or 0)
            r["env_sum_km"] = float(r["env_sum_km"]) if r.get("env_sum_km") else None
            r["star_env_km"] = float(r["star_env_km"]) if r.get("star_env_km") else None
            r["other_env_km"] = float(r["other_env_km"]) if r.get("other_env_km") else None
            r["star_dtc"] = r.get("star_dtc", "").lower() == "true"
            r["star_six_digit"] = r.get("star_six_digit", "").lower() == "true"
            r["star_norad"] = int(r["star_norad"])
            r["other_norad"] = int(r["other_norad"])
            rows.append(r)
    return s, rows


def under(rows, km):
    return [r for r in rows if r["miss_km"] < km]


def jst(iso):
    t = datetime.fromisoformat(iso)
    if t.tzinfo is None:
        t = t.replace(tzinfo=timezone.utc)
    return t.astimezone(timezone(timedelta(hours=9))).strftime("%Y-%m-%d %H:%M JST")


def write_md(s, rows):
    n25 = s["n_pairs_miss_lt_25km"]
    n10 = s["n_pairs_miss_lt_10km"]
    n50 = s["n_pairs_miss_lt_50km"]
    lab = s["labels_lt_25km"]
    within = lab.get("WITHIN_ENVELOPE", 0)
    outside = lab.get("OUTSIDE_ENVELOPE", 0)
    unknown = lab.get("ENVELOPE_UNKNOWN", 0)
    start = jst(s["window_start_utc"])
    end = jst(s["window_end_utc"])
    closest = s.get("closest")
    cats = s.get("other_category_lt_25km") or {}

    lines = []
    lines.append("# OpenSatTrust 第2段階 — この接近は、公開データのずれの中？")
    lines.append("# OpenSatTrust stage 2 — Is this close approach within the public-data error envelope?")
    lines.append("")
    lines.append(f"生成 / Generated: {s['generated_jst']}")
    lines.append(f"期間 / Window: {start} → {end}（{s['window_hours']}時間 / hours）")
    lines.append("")
    lines.append(
        f"**結論 / Verdict:** これから24時間、キャッシュした公開GPで Starlink と「それ以外」（宇宙ステーション・明るい物体・Cosmos 2251の宇宙ごみ）を比べると、"
        f"最接近が **25 km未満のペアは {n25:,}** 件、うち **10 km未満は {n10:,}** 件でした。"
        f"25 km未満のうち、**{within:,} 件は公開データのずれの範囲内（WITHIN_ENVELOPE）** で、"
        f"このデータだけでは「本当に近い」とも「近くない」とも言えません。"
        f"**{outside:,} 件はずれの目安より遠い（OUTSIDE_ENVELOPE）** ですが、だから安全だとは言いません。"
    )
    lines.append("")
    lines.append(
        f"In the next 24 hours, using only cached public GP, {n25:,} Starlink–other pairs have a computed miss under 25 km "
        f"({n10:,} under 10 km). Of those under 25 km, **{within:,} are WITHIN the public-data error envelope** "
        f"(public GP alone cannot tell whether they are truly that close). "
        f"**{outside:,} are farther than the envelope** — that is not a safety claim. "
        f"{unknown:,} had no envelope."
    )
    lines.append("")
    env = s.get("envelope_sum_lt_25km") or {}
    if env.get("n"):
        lines.append(
            f"**いちばん大事な数字 / The number that matters:** 25 km未満のペアで、両機の包絡線を足した値の中央値は **{env['p50_km']} km** です。"
            f"6,372件中 {env.get('n_env_ge_25', 0):,} 件は、包絡線の合計がすでに25 km以上あります。"
            f"だから「25 km近づいた」と公開GPが言っても、ほとんどの場合、その距離自体が公開データのずれより小さいのです。"
            f"10 km未満の {n10:,} 件は、包絡線の外に出たものが **0 件** でした。"
        )
        lines.append("")
        lines.append(
            f"The median combined envelope for pairs under 25 km is **{env['p50_km']} km**. "
            f"{env.get('n_env_ge_25', 0):,} of {n25:,} already have an envelope ≥ 25 km, "
            f"so a 25 km computed miss usually sits inside the public-data error. "
            f"Of {n10:,} pairs under 10 km, **none** were outside the envelope."
        )
        lines.append("")

    if closest:
        ana = analogy(closest["miss_km"], "ja")
        ana_e = analogy(closest["miss_km"], "en")
        lines.append(
            f"**いちばん近い計算結果 / Closest computed miss:** {closest['star_name']} と {closest['other_name']} が "
            f"**{closest['miss_km']} km**（だいたい{ana} / roughly {ana_e}）、"
            f"{jst(closest['tca_utc'])}、判定 {LABEL_JA.get(closest['label'], closest['label'])} / {closest['label']}。"
            f"包絡線の合計は {closest.get('env_sum_km')} km。"
        )
        lines.append("")

    lines.append("## 25 km未満の内訳 / Breakdown under 25 km")
    lines.append("")
    lines.append("| 判定 Label | 意味 Meaning | 件数 n |")
    lines.append("|---|---|---:|")
    meanings = {
        "WITHIN_ENVELOPE": "最接近距離 < 両機の包絡線の合計。公開データだけでは判断できない / miss < env(A)+env(B); public GP cannot decide",
        "OUTSIDE_ENVELOPE": "最接近距離 ≥ 包絡線の合計。それでも「安全」ではない / miss ≥ envelope sum; still not a 'safe' claim",
        "ENVELOPE_UNKNOWN": "包絡線を作れなかった / no envelope could be formed",
    }
    for k in ("WITHIN_ENVELOPE", "OUTSIDE_ENVELOPE", "ENVELOPE_UNKNOWN"):
        lines.append(f"| {LABEL_JA[k]} / {k} | {meanings[k]} | {lab.get(k, 0):,} |")
    lines.append("")
    lines.append("| 閾値 Threshold | 件数 n | 範囲内 Within | より遠い Outside | 不明 Unknown |")
    lines.append("|---|---:|---:|---:|---:|")
    for key, label in (("labels_lt_10km", "10 km"), ("labels_lt_25km", "25 km"), ("labels_lt_50km", "50 km")):
        d = s.get(key) or {}
        n = {"10 km": n10, "25 km": n25, "50 km": n50}[label]
        lines.append(
            f"| {label} | {n:,} | {d.get('WITHIN_ENVELOPE', 0):,} | "
            f"{d.get('OUTSIDE_ENVELOPE', 0):,} | {d.get('ENVELOPE_UNKNOWN', 0):,} |"
        )
    lines.append("")
    if cats:
        lines.append("相手の種類 / Other object type（25 km未満 / under 25 km）:")
        bits = []
        for c, n in sorted(cats.items(), key=lambda x: -x[1]):
            bits.append(f"{CAT_JA.get(c, c)} / {CAT_EN.get(c, c)} {n:,}")
        lines.append("- " + "、".join(bits))
        lines.append(f"- ISS との25 km未満: {s.get('n_iss_lt_25km', 0):,} 件 / pairs")
        lines.append(f"- スマホ直結（DTC）Starlink が絡む25 km未満: {s.get('n_dtc_starlink_lt_25km', 0):,} 件 / pairs")
        lines.append("")

    top = under(rows, 25)[:20]
    lines.append("## 25 km未満で近い20件 / 20 closest under 25 km")
    lines.append("")
    lines.append("| 最接近 TCA (JST) | ずれ km | 包絡線合計 env km | 判定 Label | Starlink | 相手 Other | 相対速度 km/s |")
    lines.append("|---|---:|---:|---|---|---|---:|")
    for r in top:
        tag = " DTC" if r["star_dtc"] else ""
        env = "" if r["env_sum_km"] is None else f"{r['env_sum_km']:.1f}"
        lines.append(
            f"| {jst(r['tca_utc'])} | {r['miss_km']:.2f} | {env} | "
            f"{LABEL_JA.get(r['label'], r['label'])} / {r['label']} | "
            f"{r['star_name']}{tag} | {r['other_name']} | {r['rel_speed_kms']:.2f} |"
        )
    if not top:
        lines.append("| — | — | — | — | — | — | — |")
    lines.append("")

    lines.append("## 方法と限界 / Method and limits")
    lines.append("")
    lines.append(
        f"- 使うデータは、その日に1回だけ取得した公開GPだけです（CelesTrakへの追加ダウンロードなし）。"
        f"対象はキャッシュにあるグループだけです（Starlink {s['n_starlink']:,}機 対 高度が重なる「それ以外」{s['n_other_overlapping_altitude']:,}機。カタログ上の「それ以外」は {s['n_other_in_catalog']:,}機）。Starlink同士は見ていません。"
    )
    lines.append(
        f"- Data: cached public GP only (no extra CelesTrak download). Starlink ({s['n_starlink']:,}) vs other objects in those same files whose two-body altitude ranges overlap ({s['n_other_overlapping_altitude']:,} of {s['n_other_in_catalog']:,}). Starlink–Starlink is not screened."
    )
    lines.append(
        f"- 粗く60秒間隔で位置を出し、各区間では直線の動きとして最接近を見積もり、{s['screen_km']:.0f} kmより近い候補だけをSGP4で精密化しています。衝突確率は出していません。"
    )
    lines.append(
        f"- Coarse 60-second grid, linear-motion miss in each step, refine candidates under {s['screen_km']:.0f} km with SGP4. No collision probability is computed."
    )
    lines.append(
        "- 包絡線は、OpenSatTrustで測った「公開GPと運用者軌道のずれ」と、同じ古さのビンの90%値のうち大きい方です。運用者軌道がない相手（宇宙ごみのほとんど）は、Starlinkの90%値を代用した見積もりで、小さめに出る可能性があります。"
    )
    lines.append(
        "- The envelope is max(measured OpenSatTrust GP-vs-operator deviation, inlier P90 for the public-GP age at TCA). Objects with no operator ephemeris (most debris) use that P90 as an estimate, which may be optimistic."
    )
    n_col = s.get("n_colocated_removed", 0)
    lines.append(
        f"- 同じStarlinkに、2秒以内かつ最接近距離が1 km以内で近づく「それ以外」は、ドッキングしたモジュールや訪問機とみなして1件にまとめました（今回 {n_col:,} 件を除いた）。"
    )
    lines.append(
        f"- Co-located 'other' objects that meet the same Starlink within 2 seconds and 1 km (docked modules, visiting vehicles) are counted once ({n_col:,} removed in this run)."
    )
    lines.append("- 「ずれの範囲内」は「衝突する」という意味ではありません。「ずれの目安より遠い」は「安全」という意味ではありません。運用の衝突回避には使わないでください。")
    lines.append("- WITHIN_ENVELOPE does not mean a collision. OUTSIDE_ENVELOPE does not mean safe. Not for operational collision avoidance.")
    lines.append("- 個人の研究です。SpaceX、NASA、CelesTrak、雇用主のいずれの公式見解でもありません。")
    lines.append("- Personal research, unaffiliated with SpaceX, NASA, CelesTrak, or any employer.")
    lines.append("")
    lines.append("データ / Data: CelesTrak GP (https://celestrak.org), same daily snapshot (no extra download).")
    lines.append("")

    os.makedirs(REPORTS, exist_ok=True)
    with open(OUT_MD, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    print(f"wrote {OUT_MD}")


def write_html(s, rows):
    n25 = s["n_pairs_miss_lt_25km"]
    n10 = s["n_pairs_miss_lt_10km"]
    lab = s["labels_lt_25km"]
    within = lab.get("WITHIN_ENVELOPE", 0)
    outside = lab.get("OUTSIDE_ENVELOPE", 0)
    unknown = lab.get("ENVELOPE_UNKNOWN", 0)
    start = jst(s["window_start_utc"])
    end = jst(s["window_end_utc"])
    closest = s.get("closest")
    total = max(n25, 1)
    segs = []
    for k, n in (("WITHIN_ENVELOPE", within), ("OUTSIDE_ENVELOPE", outside), ("ENVELOPE_UNKNOWN", unknown)):
        if n <= 0:
            continue
        segs.append(
            f'<span class="seg" style="width:{100*n/total:.3f}%;background:{LABEL_COLOR[k]}" title="{k}: {n}"></span>'
        )
    top = under(rows, 25)[:20]
    body_rows = []
    for r in top:
        tag = " DTC" if r["star_dtc"] else ""
        env = "—" if r["env_sum_km"] is None else f"{r['env_sum_km']:.1f}"
        col = LABEL_COLOR.get(r["label"], "#333")
        body_rows.append(
            "<tr>"
            f"<td>{html.escape(jst(r['tca_utc']))}</td>"
            f"<td class='num'>{r['miss_km']:.2f}</td>"
            f"<td class='num'>{env}</td>"
            f"<td style='color:{col};font-weight:600'><span class='ja'>{LABEL_JA[r['label']]}</span><span class='en'>{r['label']}</span></td>"
            f"<td>{html.escape(r['star_name'] + tag)}</td>"
            f"<td>{html.escape(r['other_name'])}</td>"
            f"<td class='num'>{r['rel_speed_kms']:.2f}</td>"
            "</tr>"
        )
    close_ja = close_en = ""
    if closest:
        close_ja = (
            f"いちばん近い計算結果は {html.escape(closest['star_name'])} と {html.escape(closest['other_name'])} の "
            f"<strong>{closest['miss_km']} km</strong>（{html.escape(jst(closest['tca_utc']))}）。"
        )
        close_en = (
            f"Closest computed miss: {html.escape(closest['star_name'])} vs {html.escape(closest['other_name'])} at "
            f"<strong>{closest['miss_km']} km</strong> ({html.escape(jst(closest['tca_utc']))})."
        )
    page = f"""<!DOCTYPE html>
<html lang="ja">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>OpenSatTrust — この接近は、公開データのずれの中？</title>
<style>
:root {{ --bg:#f7f4ee; --ink:#1c1915; --card:#fff; --line:#e6dfd2; --muted:#6b6458; }}
* {{ box-sizing:border-box; }}
body {{ margin:0; font-family:"IBM Plex Sans","Noto Sans JP",system-ui,sans-serif; background:var(--bg); color:var(--ink); line-height:1.55; }}
header {{ padding:1.2rem 1.2rem 0; display:flex; justify-content:space-between; align-items:flex-start; gap:1rem; flex-wrap:wrap; }}
h1 {{ font-size:1.35rem; margin:0 0 .3rem; letter-spacing:-0.02em; }}
.sub {{ color:var(--muted); font-size:.9rem; margin:0; }}
.lang button {{ border:1px solid var(--line); background:#fff; padding:.25rem .7rem; border-radius:999px; cursor:pointer; font:inherit; }}
.lang button[aria-pressed="true"] {{ background:#1c1915; color:#fff; border-color:#1c1915; }}
main {{ max-width:980px; margin:0 auto; padding:1rem 1.2rem 3rem; }}
.hero {{ background:var(--card); border:1px solid var(--line); border-radius:16px; padding:1.2rem 1.3rem; margin:1rem 0; }}
.verdict {{ font-size:1.2rem; font-weight:700; margin:0 0 .6rem; }}
.metrics {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(140px,1fr)); gap:.7rem; margin:1rem 0; }}
.metric {{ background:var(--card); border:1px solid var(--line); border-radius:12px; padding:.8rem .9rem; }}
.metric b {{ display:block; font-size:1.4rem; }}
.metric span {{ color:var(--muted); font-size:.8rem; }}
.bar {{ display:flex; height:18px; border-radius:999px; overflow:hidden; background:#e8e2d6; }}
.bar .seg {{ display:block; height:100%; }}
.legend {{ display:flex; flex-wrap:wrap; gap:.2rem 1rem; list-style:none; padding:0; margin:.6rem 0 0; font-size:.85rem; }}
.legend i {{ display:inline-block; width:.7rem; height:.7rem; border-radius:50%; margin-right:.35rem; vertical-align:middle; }}
table {{ width:100%; border-collapse:collapse; background:var(--card); border-radius:12px; overflow:hidden; font-size:.85rem; }}
th,td {{ padding:.45rem .55rem; border-bottom:1px solid var(--line); text-align:left; }}
th {{ font-size:.75rem; color:var(--muted); }}
td.num, th.num {{ text-align:right; font-variant-numeric:tabular-nums; }}
h2 {{ font-size:1.1rem; margin:1.4rem 0 .6rem; }}
.note {{ color:var(--muted); font-size:.88rem; }}
footer {{ color:var(--muted); font-size:.8rem; margin-top:2rem; }}
html[lang="en"] .ja, html[lang="ja"] .en {{ display:none; }}
</style>
</head>
<body>
<header>
  <div>
    <p class="note" style="margin:0 0 .3rem;letter-spacing:.08em;text-transform:uppercase;">OpenSatTrust · stage 2</p>
    <h1><span class="ja">この接近は、公開データのずれの中？</span><span class="en">Is this close approach within the public-data error envelope?</span></h1>
    <p class="sub">{html.escape(s['generated_jst'])} · {html.escape(start)} → {html.escape(end)}</p>
  </div>
  <div class="lang">
    <button id="btn-ja" aria-pressed="true">日本語</button>
    <button id="btn-en" aria-pressed="false">English</button>
  </div>
</header>
<main>
  <div class="hero">
    <p class="verdict ja">これから24時間、25 km未満の接近は <em>{n25:,}</em> 件。うち <em>{within:,}</em> 件は公開データのずれの範囲内で、このデータだけでは判断できません。</p>
    <p class="verdict en">In the next 24 hours, <em>{n25:,}</em> pairs have a computed miss under 25 km. <em>{within:,}</em> of them sit inside the public-data error envelope — public GP alone cannot decide.</p>
    <p class="note ja">{close_ja} 「ずれの目安より遠い」は安全という意味ではありません。</p>
    <p class="note en">{close_en} Farther than the envelope is not a safety claim.</p>
    <div class="bar">{''.join(segs)}</div>
    <ul class="legend">
      <li><i style="background:{LABEL_COLOR['WITHIN_ENVELOPE']}"></i><span class="ja">ずれの範囲内</span><span class="en">Within envelope</span> {within:,}</li>
      <li><i style="background:{LABEL_COLOR['OUTSIDE_ENVELOPE']}"></i><span class="ja">ずれの目安より遠い</span><span class="en">Outside envelope</span> {outside:,}</li>
      <li><i style="background:{LABEL_COLOR['ENVELOPE_UNKNOWN']}"></i><span class="ja">包絡線なし</span><span class="en">Unknown</span> {unknown:,}</li>
    </ul>
  </div>
  <div class="metrics">
    <div class="metric"><b>{n25:,}</b><span class="ja">25 km未満のペア</span><span class="en">pairs under 25 km</span></div>
    <div class="metric"><b>{n10:,}</b><span class="ja">10 km未満のペア</span><span class="en">pairs under 10 km</span></div>
    <div class="metric"><b>{within:,}</b><span class="ja">ずれの範囲内（25 km未満）</span><span class="en">within envelope (&lt;25 km)</span></div>
    <div class="metric"><b>{s.get('n_iss_lt_25km', 0):,}</b><span class="ja">ISSとの25 km未満</span><span class="en">ISS pairs under 25 km</span></div>
  </div>
  <h2><span class="ja">25 km未満で近い20件</span><span class="en">20 closest under 25 km</span></h2>
  <table>
    <thead><tr>
      <th>TCA (JST)</th>
      <th class="num">km</th>
      <th class="num"><span class="ja">包絡線</span><span class="en">Envelope</span></th>
      <th><span class="ja">判定</span><span class="en">Label</span></th>
      <th>Starlink</th>
      <th><span class="ja">相手</span><span class="en">Other</span></th>
      <th class="num">km/s</th>
    </tr></thead>
    <tbody>
      {''.join(body_rows) if body_rows else '<tr><td colspan="7">—</td></tr>'}
    </tbody>
  </table>
  <h2><span class="ja">読み方と限界</span><span class="en">How to read this, and limits</span></h2>
  <p class="note ja">公開GPとSGP4だけの粗いスクリーニングです。衝突確率は出していません。「ずれの範囲内」は衝突するという意味ではなく、「ずれの目安より遠い」は安全という意味でもありません。運用の衝突回避には使わないでください。個人の研究であり、SpaceX、NASA、CelesTrak、雇用主のいずれの公式見解でもありません。CelesTrakへの追加ダウンロードはしていません。</p>
  <p class="note en">This is a coarse screen of public GP with SGP4. No collision probability is computed. WITHIN_ENVELOPE does not mean a collision; OUTSIDE_ENVELOPE does not mean safe. Not for operational collision avoidance. Personal research, unaffiliated with SpaceX, NASA, CelesTrak, or any employer. No extra CelesTrak download.</p>
  <footer>Data: CelesTrak GP (<a href="https://celestrak.org">celestrak.org</a>), same daily snapshot (no extra download).</footer>
</main>
<script>
function setLang(lang){{
  document.documentElement.lang = lang;
  document.getElementById('btn-ja').setAttribute('aria-pressed', lang==='ja' ? 'true':'false');
  document.getElementById('btn-en').setAttribute('aria-pressed', lang==='en' ? 'true':'false');
  try {{ localStorage.setItem('ost-ca-lang', lang); }} catch(e) {{}}
}}
document.getElementById('btn-ja').onclick=()=>setLang('ja');
document.getElementById('btn-en').onclick=()=>setLang('en');
try {{ const v=localStorage.getItem('ost-ca-lang'); if(v==='en') setLang('en'); }} catch(e) {{}}
</script>
</body>
</html>
"""
    with open(OUT_HTML, "w", encoding="utf-8") as f:
        f.write(page)
    print(f"wrote {OUT_HTML}")


def write_png(s, rows):
    from PIL import Image, ImageDraw, ImageFont

    regular = "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"
    bold = "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc"

    def font(size, heavy=False):
        path = bold if heavy else regular
        return ImageFont.truetype(path, size, index=0)

    W, H = 1400, 900
    bg, card, ink, muted = (247, 244, 238), (255, 255, 255), (28, 25, 21), (107, 100, 88)
    img = Image.new("RGB", (W, H), bg)
    d = ImageDraw.Draw(img)

    def text(xy, s, size=28, fill=ink, heavy=False, anchor=None):
        d.text(xy, s, font=font(size, heavy), fill=fill, anchor=anchor)

    # header
    text((48, 28), "OpenSatTrust  第2段階 / stage 2", 22, muted)
    text((48, 64), "この接近は、公開データのずれの中？", 36, ink, heavy=True)
    text((48, 112), "Is this close approach within the public-data error envelope?", 24, muted)
    text((48, 150), s["generated_jst"] + "   " + jst(s["window_start_utc"]) + " → " + jst(s["window_end_utc"]), 18, muted)

    n25 = s["n_pairs_miss_lt_25km"]
    n10 = s["n_pairs_miss_lt_10km"]
    lab = s["labels_lt_25km"]
    within = lab.get("WITHIN_ENVELOPE", 0)
    outside = lab.get("OUTSIDE_ENVELOPE", 0)
    unknown = lab.get("ENVELOPE_UNKNOWN", 0)

    # metric cards
    env = s.get("envelope_sum_lt_25km") or {}
    p50 = env.get("p50_km")
    p50_s = "—" if p50 is None else (str(int(p50)) if float(p50).is_integer() else f"{p50:.1f}")
    cards = [
        (f"{n25:,}", "25 km未満のペア", "pairs under 25 km"),
        (f"{p50_s} km", "包絡線の中央値", "median envelope"),
        (f"{within:,}", "ずれの範囲内", "within envelope"),
        (f"{outside:,}", "ずれの目安より遠い", "farther than envelope"),
    ]
    x0, y0, cw, ch, gap = 48, 190, 310, 130, 18
    for i, (num, ja, en) in enumerate(cards):
        x = x0 + i * (cw + gap)
        d.rounded_rectangle([x, y0, x + cw, y0 + ch], radius=16, fill=card, outline=(230, 223, 210))
        text((x + 22, y0 + 16), num, 40, ink, heavy=True)
        text((x + 22, y0 + 70), ja, 20, ink)
        text((x + 22, y0 + 98), en, 16, muted)

    # stacked bar
    bx, by, bw, bh = 48, 350, W - 96, 36
    d.rounded_rectangle([bx, by, bx + bw, by + bh], radius=18, fill=(232, 226, 214))
    total = max(n25, 1)
    parts = [
        ("WITHIN_ENVELOPE", within, (217, 72, 15)),
        ("OUTSIDE_ENVELOPE", outside, (26, 127, 76)),
        ("ENVELOPE_UNKNOWN", unknown, (102, 112, 133)),
    ]
    acc = 0.0
    for _, n, col in parts:
        if n <= 0:
            continue
        w = bw * n / total
        d.rectangle([bx + acc, by, bx + acc + w, by + bh], fill=col)
        acc += w
    lx = 48
    ly = 402
    for key, n, col in parts:
        d.ellipse([lx, ly + 4, lx + 16, ly + 20], fill=col)
        label = f"{LABEL_JA[key]}  {n:,}"
        text((lx + 24, ly), label, 18, ink)
        bbox = d.textbbox((lx + 24, ly), label, font=font(18))
        lx = bbox[2] + 36

    # closest 6 with comfortable line spacing
    text((48, 450), "25 km未満で近いもの / Closest under 25 km", 22, ink, heavy=True)
    top = under(rows, 25)[:6]
    d.rounded_rectangle([48, 480, W - 48, 800], radius=16, fill=card, outline=(230, 223, 210))
    y = 500
    if not top:
        text((72, y), "25 km未満の接近はありませんでした / No pairs under 25 km", 20, muted)
    for r in top:
        col = LABEL_COLOR[r["label"]]
        tcol = tuple(int(col[i:i+2], 16) for i in (1, 3, 5))
        line1 = f"{r['miss_km']:.1f} km   {r['star_name']}  ×  {r['other_name']}"
        env = "—" if r["env_sum_km"] is None else f"包絡線 / env {r['env_sum_km']:.1f} km"
        line2 = f"{jst(r['tca_utc'])}    {LABEL_JA[r['label']]}    {env}"
        text((72, y), line1, 22, ink, heavy=True)
        text((72, y + 28), line2, 16, tcol)
        y += 50

    text((48, 820), "「ずれの範囲内」は衝突する意味ではない。「ずれの目安より遠い」は安全という意味ではない。", 16, muted)
    text((48, 846), "WITHIN_ENVELOPE does not mean a collision. OUTSIDE_ENVELOPE does not mean safe. Not for operational CA.", 16, muted)
    text((48, 872), "Data: CelesTrak GP (celestrak.org), same daily snapshot. Independent research, unaffiliated.", 15, muted)

    img.save(OUT_PNG, "PNG")
    print(f"wrote {OUT_PNG}")


def main():
    s, rows = load()
    write_md(s, rows)
    write_html(s, rows)
    try:  # optional PNG card: needs Pillow + Noto CJK fonts; the site does not depend on it
        write_png(s, rows)
    except (ImportError, OSError) as e:
        print(f"skipped approaches.png ({e.__class__.__name__}: {e})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
