"""Build compact site data from the project's own outputs.

Inputs : ../data/summary.json, ../data/trust_latest.csv, ../data/approaches_summary.json,
         ../data/approaches_latest.csv, and the public GP snapshot files listed in summary.json.
Outputs: assets/data-core.js  (numbers, names, trust classes, approaches; loaded first)
         assets/orbits.js     (display-only orbit fits; loaded lazily for the globe)
         data/*               (download copies, local paths removed)

Redistribution note: the site does NOT ship raw GP/SupGP element sets. For the globe it ships a
display-only fit (circular-ish orbit with secular drift) sampled from SGP4 over the screening window.
Typical fit error is a few km (see `fit_stats` in data-core.js). Not for any operational use.
"""
import base64, csv, gzip, json, math, os, re, shutil, sys
from datetime import datetime, timezone

import numpy as np
from sgp4.api import Satrec, SatrecArray, jday
from sgp4 import omm

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from ost import public_guard  # about-me #33: allow-list for everything that becomes public

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
D = os.environ.get("OST_DATA_DIR", os.path.join(ROOT, "data"))
OUT = HERE
RE_KM = 6371.0

summary = json.load(open(os.path.join(D, "summary.json"), encoding="utf-8"))
appr = json.load(open(os.path.join(D, "approaches_summary.json"), encoding="utf-8"))
trust = {int(r["norad"]): r for r in csv.DictReader(open(os.path.join(D, "trust_latest.csv"), encoding="utf-8"))}


def snap_path(s):
    p = s.get("path", "")
    if os.path.exists(p):
        return p
    alt = os.path.join(os.environ.get("OST_RAW", os.path.join(ROOT, "data", "raw")), os.path.basename(os.path.dirname(p)), os.path.basename(p))
    return alt


# Latest public GP per NORAD across the snapshots the run used (same rule as score.py)
gp = {}
for s in summary["snapshots"]["gp_snapshots"]:
    with gzip.open(snap_path(s), "rt", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            try:
                n = int(row["NORAD_CAT_ID"]); ep = row["EPOCH"]
            except (KeyError, ValueError):
                continue
            if n not in gp or ep > gp[n][0]["EPOCH"]:
                gp[n] = (row, s["name"])
missing = set(trust) - set(gp)
assert not missing, missing
nor = sorted(gp)
N = len(nor)
idx = {n: i for i, n in enumerate(nor)}
t_ref = datetime.fromisoformat(appr["window_start_utc"])

# ---- display-only orbit fit -------------------------------------------------------------
recs = []
for n in nor:
    r = Satrec(); omm.initialize(r, gp[n][0]); recs.append(r)
ts = np.arange(-2 * 3600, 30 * 3600 + 1, 300.0)
jd0, fr0 = jday(t_ref.year, t_ref.month, t_ref.day, t_ref.hour, t_ref.minute, t_ref.second + t_ref.microsecond / 1e6)
e, r, v = SatrecArray(recs).sgp4(np.full(len(ts), jd0), fr0 + ts / 86400.0)
NP = 11  # incl, Om0, OmDot, u: c0 c1 c2 s1 c1h, r: r0 s1 c1
P = np.zeros((N, NP), dtype=np.float64)
ok = np.ones(N, dtype=bool)
fit_max = []
th = ts / 3600.0  # hours, keeps coefficients well scaled for float32
for k in range(N):
    if (e[k] != 0).any():
        ok[k] = False; continue
    R, V = r[k], v[k]
    h = np.cross(R, V); h /= np.linalg.norm(h, axis=1)[:, None]
    inc = np.arccos(np.clip(h[:, 2], -1, 1)); Om = np.unwrap(np.arctan2(h[:, 0], -h[:, 1]))
    i0 = float(inc.mean())
    pO = np.polyfit(th, Om, 1)
    Omf = pO[0] * th + pO[1]
    cO, sO = np.cos(Omf), np.sin(Omf)
    xp = R[:, 0] * cO + R[:, 1] * sO
    yp = (-R[:, 0] * sO + R[:, 1] * cO) * np.cos(i0) + R[:, 2] * np.sin(i0)
    u = np.unwrap(np.arctan2(yp, xp)); rr = np.linalg.norm(R, axis=1)
    n0 = np.polyfit(th, u, 1)[0]
    for _ in range(2):
        Xu = np.stack([np.ones_like(th), th, th ** 2, np.sin(n0 * th), np.cos(n0 * th)], 1)
        cu = np.linalg.lstsq(Xu, u, rcond=None)[0]
        n0 = cu[1]
    Xr = np.stack([np.ones_like(th), np.sin(n0 * th), np.cos(n0 * th)], 1)
    cr = np.linalg.lstsq(Xr, rr, rcond=None)[0]
    uf, rf = Xu @ cu, Xr @ cr
    pos = np.stack([rf * (np.cos(uf) * cO - np.sin(uf) * np.cos(i0) * sO), rf * (np.cos(uf) * sO + np.sin(uf) * np.cos(i0) * cO), rf * np.sin(uf) * np.sin(i0)], 1)
    fit_max.append(float(np.linalg.norm(pos - R, axis=1).max()))
    # store n0 implicitly: the client uses c1 (linear rate) as the harmonic frequency; refit if needed
    P[k] = [i0, pO[1], pO[0], cu[0], cu[1], cu[2], cu[3], cu[4], cr[0], cr[1], cr[2]]
fm = np.array(fit_max)
fit_stats = {"n": int(ok.sum()), "max_err_km_p50": round(float(np.median(fm)), 2), "max_err_km_p90": round(float(np.percentile(fm, 90)), 2),
             "max_err_km_p99": round(float(np.percentile(fm, 99)), 2), "max_err_km_max": round(float(fm.max()), 1), "window_h": [-2, 30]}
print("fit", fit_stats)

# ---- per-object fields -------------------------------------------------------------------
B64 = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/"
G = {"TRUST": 0, "WATCH": 1, "STALE": 2, "DIVERGED": 3, "UNUSABLE": 4}
SRC = ["starlink", "stations", "visual", "cosmos-2251-debris"]
obj = {k: [] for k in ["norad", "name", "oid", "gpH"]}
flags = []
prev_launch = None
TF = np.full((N, public_guard.TF_COLS), np.nan, dtype=np.float32)  # err_km, age_days, timing_s (all unsigned; about-me #33)
for k, n in enumerate(nor):
    row, src = gp[n]
    t = trust.get(n)
    name = row["OBJECT_NAME"]
    obj["norad"].append(n - (nor[k - 1] if k else 0))  # delta-encoded
    obj["name"].append("~" + name[9:] if name.startswith("STARLINK-") else name)
    oid = row.get("OBJECT_ID", "") or ""
    launch = oid[:8]
    obj["oid"].append("~" + oid[8:] if (k and launch and launch == prev_launch) else oid)  # "~X" = same launch as previous object
    prev_launch = launch
    ep = datetime.fromisoformat(row["EPOCH"]).replace(tzinfo=timezone.utc)
    obj["gpH"].append(0 if t else round((t_ref - ep).total_seconds() / 3600))  # only needed for objects without a trust grade
    g = G[t["grade"]] if t else -1
    dtc = 1 if (t and t["dtc"] == "True") else 0
    six = 1 if n >= 100000 else 0
    if t:
        # Only unsigned values leave this script (about-me #33): the sign of the timing / along-track
        # components is withheld from every public file until the owner approves releasing it.
        TF[k] = [float(t["err_km"]), float(t["age_days"]), abs(float(t["timing_s"]))]
    srcI = SRC.index(src) if src in SRC else 0
    # two base64-alphabet chars per object: (g+1) + 6*dtc + 12*six (<24), then src + 4*orbit_ok (<8)
    flags.append(B64[(g + 1) + 6 * dtc + 12 * six] + B64[srcI + 4 * int(ok[k])])

# ---- approaches under 25 km (index-based) -------------------------------------------------
rows = list(csv.DictReader(open(os.path.join(D, "approaches_latest.csv"), encoding="utf-8")))
lt25 = sorted([x for x in rows if float(x["miss_km"]) < 25], key=lambda x: float(x["miss_km"]))
CAT = ["bright", "debris", "station"]
# packed: float32 columns [a, b, miss_km, env_sum_km, outside(0/1), rel_speed, tca_s_from_t_ref, other_cat]
APL = [x for x in lt25]
APM = np.array([[idx[int(x["star_norad"])], idx[int(x["other_norad"])], float(x["miss_km"]), float(x["env_sum_km"]),
                 1 if x["label"] == "OUTSIDE_ENVELOPE" else 0, float(x["rel_speed_kms"]),
                 (datetime.fromisoformat(x["tca_utc"]) - t_ref).total_seconds(), CAT.index(x["other_category"]) if x["other_category"] in CAT else -1]
                for x in lt25], dtype=np.float64).reshape(-1, 8)

# ---- self-check of headline numbers ------------------------------------------------------
st = [t for t in trust.values() if t["category"] == "starlink"]
check = {
    "starlink_n": len(st), "trust_n": sum(t["grade"] == "TRUST" for t in st),
    "div_unus_n": sum(t["grade"] in ("DIVERGED", "UNUSABLE") for t in st),
    "err_ge_25_n": sum(float(t["err_km"]) >= 25 for t in st), "err_ge_100_n": sum(float(t["err_km"]) >= 100 for t in st),
    "median_km": round(float(np.median([float(t["err_km"]) for t in st])), 3),
    "appr_lt25": len(lt25), "appr_within": sum(x["label"] == "WITHIN_ENVELOPE" for x in lt25),
    "appr_outside": sum(x["label"] == "OUTSIDE_ENVELOPE" for x in lt25),
    "closest_km": float(lt25[0]["miss_km"]) if lt25 else None,
}
assert check["starlink_n"] == summary["starlink"]["n"]
assert check["trust_n"] == summary["starlink"]["grades"]["TRUST"]
assert check["div_unus_n"] == summary["starlink"]["grades"]["DIVERGED"] + summary["starlink"]["grades"]["UNUSABLE"]
assert abs(check["median_km"] - summary["starlink"]["p50_km"]) < 0.01
assert check["appr_lt25"] == appr["n_pairs_miss_lt_25km"]
assert check["appr_within"] == appr["labels_lt_25km"]["WITHIN_ENVELOPE"]
assert check["appr_outside"] == appr["labels_lt_25km"]["OUTSIDE_ENVELOPE"]
assert check["closest_km"] == appr["closest"]["miss_km"]
print(json.dumps(check))


def pack_ap(M):
    """Column-packed little-endian buffer: u16 a, u16 b, f32 miss, f32 env, u8 (outside + 2*(cat+1)), u16 speed*1000, i32 tca deciseconds."""
    n = len(M)
    parts = [M[:, 0].astype("<u2"), M[:, 1].astype("<u2"), M[:, 2].astype("<f4"), M[:, 3].astype("<f4"),
             (M[:, 4] + 2 * (M[:, 7] + 1)).astype("u1"), np.round(M[:, 5] * 1000).astype("<u2"), np.round(M[:, 6] * 10).astype("<i4")]
    buf = b"".join(np.ascontiguousarray(p).tobytes() for p in parts)
    assert len(buf) == n * 19
    return base64.b64encode(buf).decode()


def history_rows():
    """One row per calendar day (UTC fetch date) from ../history/YYYY-MM-DD/{summary,approaches_summary}.json.

    Missing-day policy (METHODOLOGY.md §6): every calendar day between the first and the last
    recorded day gets a row. A day with no summary is emitted as {"date", "missing": True} (with
    the optional reason from history/YYYY-MM-DD/missing.json). Values are never interpolated."""
    import datetime as _dt
    hdir = os.environ.get("OST_HISTORY", os.path.join(ROOT, "history"))
    out = {}
    if not os.path.isdir(hdir):
        return []
    for day in sorted(os.listdir(hdir)):
        try:
            _dt.date.fromisoformat(day)
        except ValueError:
            continue
        sp, ap_ = os.path.join(hdir, day, "summary.json"), os.path.join(hdir, day, "approaches_summary.json")
        mp = os.path.join(hdir, day, "missing.json")
        if not os.path.exists(sp):
            reason = None
            if os.path.exists(mp):
                reason = (json.load(open(mp, encoding="utf-8")) or {}).get("reason")
            out[day] = {"date": day, "missing": True, "reason": reason}
            continue
        sm = json.load(open(sp, encoding="utf-8")); s_ = sm["starlink"]; g_ = s_["grades"]
        fetched = ((sm.get("snapshots") or {}).get("gp_snapshots") or [{}])[0].get("fetched_utc", "")
        row = {"date": day, "missing": False, "fetch_utc": fetched[11:16] or None,
               "n": s_["n"], "trust_pct": round(100 * g_.get("TRUST", 0) / s_["n"], 2),
               "bad_pct": round(100 * (g_.get("DIVERGED", 0) + g_.get("UNUSABLE", 0)) / s_["n"], 2),
               "ge25_pct": sm.get("starlink_err_ge_25_pct"), "p50": s_["p50_km"], "p90": s_["p90_km"],
               "iss": (sm.get("station") or {}).get("p50_km"), "ap25": None, "outside": None, "closest": None}
        if os.path.exists(ap_):
            am = json.load(open(ap_, encoding="utf-8"))
            row.update(ap25=am["n_pairs_miss_lt_25km"], outside=am["labels_lt_25km"]["OUTSIDE_ENVELOPE"], closest=am["closest"]["miss_km"] if am.get("closest") else None)
        out[day] = row
    if not out:
        return []
    days = sorted(out)
    d0, d1 = _dt.date.fromisoformat(days[0]), _dt.date.fromisoformat(days[-1])
    rows = []
    d = d0
    while d <= d1:
        k = d.isoformat()
        rows.append(out.get(k) or {"date": k, "missing": True, "reason": None})
        d += _dt.timedelta(days=1)
    return rows
    for day in sorted(os.listdir(hdir)):
        sp, ap_ = os.path.join(hdir, day, "summary.json"), os.path.join(hdir, day, "approaches_summary.json")
        if not os.path.exists(sp):
            continue
        sm = json.load(open(sp, encoding="utf-8")); s_ = sm["starlink"]; g_ = s_["grades"]
        row = {"date": day, "n": s_["n"], "trust_pct": round(100 * g_.get("TRUST", 0) / s_["n"], 2),
               "bad_pct": round(100 * (g_.get("DIVERGED", 0) + g_.get("UNUSABLE", 0)) / s_["n"], 2),
               "ge25_pct": sm.get("starlink_err_ge_25_pct"), "p50": s_["p50_km"], "p90": s_["p90_km"],
               "iss": (sm.get("station") or {}).get("p50_km"), "ap25": None, "outside": None, "closest": None}
        if os.path.exists(ap_):
            am = json.load(open(ap_, encoding="utf-8"))
            row.update(ap25=am["n_pairs_miss_lt_25km"], outside=am["labels_lt_25km"]["OUTSIDE_ENVELOPE"], closest=am["closest"]["miss_km"] if am.get("closest") else None)
        out.append(row)
    return out


S_pub, A_pub = public_guard.public_summary(summary), public_guard.public_summary(appr)


def public_csv_bytes(fn):
    """The CSV as it will be published: allow-listed columns only (about-me #33)."""
    with open(os.path.join(D, fn), newline="", encoding="utf-8") as f:
        rd = csv.DictReader(f)
        cols, out_rows = public_guard.project_csv_rows(rd.fieldnames, list(rd), fn)
    import io
    buf = io.StringIO(newline="")
    w = csv.DictWriter(buf, fieldnames=cols)
    w.writeheader(); w.writerows(out_rows)
    public_guard.check_csv_header(cols, fn)
    return buf.getvalue().encode("utf-8")


PUB_CSV = {fn: public_csv_bytes(fn) for fn in ("trust_latest.csv", "approaches_latest.csv")}
files = {fn: len(b) for fn, b in PUB_CSV.items()}
b64 = lambda a: base64.b64encode(np.ascontiguousarray(a).astype("<f4").tobytes()).decode()
core = {"t_ref": appr["window_start_utc"], "files": files, "summary": S_pub, "approaches": A_pub, "check": check,
        "fit_stats": fit_stats, "obj": obj, "flags": "".join(flags), "tf": b64(TF), "ap25": pack_ap(APM), "ap25_n": len(lt25), "src": SRC, "cat": CAT, "history": history_rows(),
        "built_utc": datetime.now(timezone.utc).isoformat(timespec="seconds")}
public_guard.check_core(core)  # stops the build BEFORE any public file is written
os.makedirs(os.path.join(OUT, "assets"), exist_ok=True)
with open(os.path.join(OUT, "assets", "data-core.js"), "w", encoding="utf-8") as f:
    f.write("window.OST_DATA=" + json.dumps(core, ensure_ascii=False, separators=(",", ":")) + ";\n")
with open(os.path.join(OUT, "assets", "orbits.js"), "w", encoding="utf-8") as f:
    f.write("window.OST_ORBITS=" + json.dumps({"t_ref": appr["window_start_utc"], "np": NP, "f32": b64(P)}, separators=(",", ":")) + ";\n")
old = os.path.join(OUT, "assets", "data.js")
if os.path.exists(old):
    os.remove(old)

os.makedirs(os.path.join(OUT, "data"), exist_ok=True)
for fn, b in PUB_CSV.items():
    with open(os.path.join(OUT, "data", fn), "wb") as f:
        f.write(b)
json.dump(S_pub, open(os.path.join(OUT, "data", "summary.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=2)
json.dump(A_pub, open(os.path.join(OUT, "data", "approaches_summary.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=2)
public_guard.check_paths([os.path.join(OUT, "data"), os.path.join(OUT, "assets", "data-core.js"), os.path.join(OUT, "assets", "orbits.js")])
for fn in ("data-core.js", "orbits.js"):
    print(fn, os.path.getsize(os.path.join(OUT, "assets", fn)))
print("objects", N, "graded", len(trust), "ap25", len(lt25))

# ---- index.html from template (SITE_URL for absolute OG links; PUBLISH=1 allows indexing) -----
site_url = os.environ.get("SITE_URL", "")
if site_url and not site_url.endswith("/"):
    site_url += "/"
html = open(os.path.join(OUT, "src", "index.html"), encoding="utf-8").read().replace("__SITE_URL__", site_url or "./")
repo_url = os.environ.get("REPO_URL", "")
if repo_url:
    html = html.replace("__REPO_URL__", repo_url)
else:  # no public repo yet: drop the link
    import re as _re
    html = _re.sub(r"<!-- OST:REPO -->.*?<!-- /OST:REPO -->", "", html, flags=_re.S)
if os.environ.get("PUBLISH") == "1":
    html = html.replace('<meta name="robots" content="noindex">', '<meta name="robots" content="index,follow">')
open(os.path.join(OUT, "index.html"), "w", encoding="utf-8").write(html)
print("index.html written", "site_url=" + (site_url or "./"))
