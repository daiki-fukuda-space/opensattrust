"""Stage 2: screen close approaches from public GP, then label them
with the OpenSatTrust public-data error envelope.

Scope (cached files only, no new CelesTrak download):
  Starlink  vs  other objects in the same GP snapshots
  (space stations, bright/visual objects, Cosmos 2251 debris).
  Window: the next 24 hours from run time.

Method (cheap two-stage screen):
  1) Drop pairs whose two-body perigee/apogee ranges do not overlap
     (with a pad).
  2) Propagate all remaining objects with SGP4 on a 60-second grid.
  3) In each 60-second step, compute the linear-motion closest approach
     and keep pairs whose linear miss is under SCREEN_KM.
  4) Refine each candidate by iterating SGP4 + the linear TCA formula.

Label (NOT a collision probability, NOT a safety judgment):
  WITHIN_ENVELOPE  — miss < env(A) + env(B)
  OUTSIDE_ENVELOPE — miss >= env(A) + env(B)
  ENVELOPE_UNKNOWN — we could not form an envelope for one of the objects

Envelope for an object at the time of closest approach (TCA):
  * If OpenSatTrust measured a GP-vs-operator deviation: use
    max(measured err_km, inlier P90 of the same age bin at TCA).
  * Otherwise (debris and most non-Starlink objects have no operator
    ephemeris): use the Starlink inlier P90 for that age, and mark it
    as an estimate — it may be optimistic for debris.

"Truth" is still a published orbit, not a measured position.
This is a consistency / honesty check of public data, not operational
conjunction assessment.
"""
from __future__ import annotations

import csv, math, os, sys
from datetime import datetime, timedelta, timezone

import numpy as np
from sgp4.api import Satrec, SatrecArray
from sgp4 import omm

from common import (
    DATA, OSA_RAW, LOCAL_RAW, AGE_EDGES, AGE_LABELS,
    utcnow, parse_epoch, jd_of, list_snapshots, latest_by_name,
    read_snapshot, age_bin, write_json,
)

MU_KM3_S2 = 398600.4418  # Earth GM, two-body radius check only
SCREEN_KM = 50.0         # keep pairs whose linear miss in a 60 s step is under this
REPORT_KM = 25.0         # headline list
STORE_KM = 50.0          # write every refined miss under this to CSV
STEP_S = 60
WINDOW_H = 24
ALT_PAD_KM = 80.0        # pad on two-body perigee/apogee overlap
TRUST_CSV = os.path.join(DATA, "trust_latest.csv")
SUMMARY_JSON = os.path.join(DATA, "summary.json")
OUT_CSV = os.path.join(DATA, "approaches_latest.csv")
OUT_JSON = os.path.join(DATA, "approaches_summary.json")

FIELDS = [
    "tca_utc", "miss_km", "rel_speed_kms",
    "label", "env_sum_km",
    "star_norad", "star_name", "star_grade", "star_err_km", "star_env_km", "star_env_source",
    "star_dtc", "star_six_digit",
    "other_norad", "other_name", "other_category", "other_grade", "other_err_km",
    "other_env_km", "other_env_source",
    "star_age_days_at_tca", "other_age_days_at_tca",
]


def require_osa_layout():
    """Confirm we can see the dated-folder snapshot layout written by fetch.py."""
    roots = [p for p in (LOCAL_RAW, OSA_RAW) if p and os.path.isdir(p)]
    gp = latest_by_name(list_snapshots(roots, "gp"))
    if not gp:
        raise SystemExit(
            f"OpenSatTrust: no GP snapshots under {roots}. "
            "Run ost/fetch.py first "
            "(it writes data/raw/YYYY-MM-DD/*_gp_*.csv.gz)."
        )
    print("layout ok: using GP snapshots:")
    for s in sorted(gp, key=lambda x: x["name"]):
        rel = s["path"]
        print(f"  {s['name']}: {s['fetched'].isoformat(timespec='seconds')}  {rel}")
    return roots, gp


def category_of(name, snap_name):
    n = (name or "").upper()
    if "STARLINK" in n:
        return "starlink"
    if snap_name == "stations" or "ISS" in n:
        return "station"
    if snap_name == "cosmos-2251-debris":
        return "debris"
    if snap_name == "visual":
        return "bright"
    return snap_name or "other"


def radius_range(row):
    """Two-body perigee/apogee radius (km) from mean motion (rev/day) and e."""
    try:
        mm = float(row["MEAN_MOTION"])
        e = float(row["ECCENTRICITY"])
    except (KeyError, ValueError):
        return None
    if mm <= 0 or e < 0 or e >= 1:
        return None
    n = mm * 2.0 * math.pi / 86400.0
    a = (MU_KM3_S2 / (n * n)) ** (1.0 / 3.0)
    return a * (1.0 - e), a * (1.0 + e)


def satrec(row):
    s = Satrec()
    omm.initialize(s, row)
    return s


def load_latest_gp():
    roots, gp_snaps = require_osa_layout()
    by_id = {}
    for s in gp_snaps:
        for row in read_snapshot(s["path"]):
            try:
                norad = int(row["NORAD_CAT_ID"])
                ep = parse_epoch(row["EPOCH"])
            except (KeyError, ValueError):
                continue
            name = row.get("OBJECT_NAME") or ""
            cat = category_of(name, s["name"])
            prev = by_id.get(norad)
            if prev is None or ep > prev["epoch"]:
                by_id[norad] = {
                    "norad": norad,
                    "name": name,
                    "category": cat,
                    "epoch": ep,
                    "row": row,
                    "snap": s["name"],
                    "fetched": s["fetched"],
                    "radii": radius_range(row),
                    "six_digit": norad >= 100000,
                    "dtc": "[DTC]" in name.upper(),
                }
    meta = {
        "gp_snapshots": [
            {
                "name": s["name"],
                "fetched_utc": s["fetched"].isoformat(timespec="seconds"),
                "path": s["path"],
            }
            for s in sorted(gp_snaps, key=lambda x: x["name"])
        ],
        "roots": roots,
        "n_unique": len(by_id),
    }
    return by_id, meta


def load_trust():
    trust = {}
    if os.path.exists(TRUST_CSV):
        with open(TRUST_CSV, encoding="utf-8") as f:
            for r in csv.DictReader(f):
                try:
                    norad = int(r["norad"])
                    err = float(r["err_km"])
                except (KeyError, ValueError):
                    continue
                trust[norad] = {
                    "grade": r.get("grade") or "",
                    "err_km": err,
                    "name": r.get("name") or "",
                }
    envelope = {}
    if os.path.exists(SUMMARY_JSON):
        import json
        with open(SUMMARY_JSON, encoding="utf-8") as f:
            summary = json.load(f)
        envelope = summary.get("envelope_inliers_err_lt_25km") or {}
    return trust, envelope


def p90_for_age(age_days, envelope):
    _, label = age_bin(max(age_days, 0.0))
    ev = envelope.get(label) or {}
    p90 = ev.get("p90_km")
    if p90 is not None:
        return float(p90), label
    # No inliers in this bin (e.g. 4–10 d tonight). Use the last bin that
    # has a P90, and a 25 km floor when the public GP is 4+ days old.
    for lab in reversed(AGE_LABELS):
        ev = envelope.get(lab) or {}
        if ev.get("p90_km") is not None:
            floor = 25.0 if age_days >= 4.0 else 0.0
            return max(float(ev["p90_km"]), floor), lab + "+fallback"
    return None, label


def envelope_for(obj, tca, trust, envelope):
    """Return (env_km, source, grade, measured_err_km, age_days)."""
    age = (tca - obj["epoch"]).total_seconds() / 86400.0
    p90, bin_label = p90_for_age(age, envelope)
    t = trust.get(obj["norad"])
    if t:
        measured = float(t["err_km"])
        env = measured if p90 is None else max(measured, p90)
        return env, "measured_or_age_p90", t["grade"], measured, age
    if p90 is None:
        return None, "unknown", None, None, age
    return p90, "age_bin_p90_estimated", None, None, age


def build_group(objects):
    """Initialize SGP4 records; drop rows that fail to initialize."""
    ok = []
    sats = []
    for o in objects:
        try:
            s = satrec(o["row"])
        except Exception:
            continue
        ok.append(o)
        sats.append(s)
    return ok, sats


def propagate(sats, times):
    """times: list of aware datetimes. Returns r, v as float32 (n, t, 3) and ok mask (n, t)."""
    arr = SatrecArray(sats)
    jd = np.empty(len(times), dtype=np.float64)
    fr = np.empty(len(times), dtype=np.float64)
    for i, t in enumerate(times):
        j, f = jd_of(t)
        jd[i] = j
        fr[i] = f
    e, r, v = arr.sgp4(jd, fr)
    ok = (e == 0)
    r = np.asarray(r, dtype=np.float32)
    v = np.asarray(v, dtype=np.float32)
    r[~ok] = np.nan
    v[~ok] = np.nan
    return r, v, ok


def linear_dmin_and_t(r0, v0, dt):
    """Closest approach of r(t)=r0+v0*t on t in [0, dt]. Vectorized over leading axes.

    r0, v0: (..., 3). Returns dmin (...) and tstar (...).
    """
    # dot(r0, v0) and |v|^2
    rv = np.sum(r0 * v0, axis=-1)
    vv = np.sum(v0 * v0, axis=-1)
    tstar = np.zeros_like(rv)
    good = vv > 1e-12
    tstar[good] = -rv[good] / vv[good]
    tstar = np.clip(tstar, 0.0, dt)
    dvec = r0 + v0 * tstar[..., None]
    dmin = np.sqrt(np.sum(dvec * dvec, axis=-1))
    return dmin, tstar


def screen_pairs(star_r, star_v, oth_r, oth_v, step_s, screen_km, times, star_ok, oth_ok):
    """Return list of (star_i, other_j, t_index, linear_miss_km).

    Processes one 'other' at a time to keep memory modest.
    """
    ns, nt, _ = star_r.shape
    no = oth_r.shape[0]
    out = []
    dt = float(step_s)
    for j in range(no):
        if not np.any(oth_ok[j]):
            continue
        r0x = star_r[:, :, 0] - oth_r[j, :, 0]
        r0y = star_r[:, :, 1] - oth_r[j, :, 1]
        r0z = star_r[:, :, 2] - oth_r[j, :, 2]
        v0x = star_v[:, :, 0] - oth_v[j, :, 0]
        v0y = star_v[:, :, 1] - oth_v[j, :, 1]
        v0z = star_v[:, :, 2] - oth_v[j, :, 2]
        rv = r0x * v0x + r0y * v0y + r0z * v0z
        vv = v0x * v0x + v0y * v0y + v0z * v0z
        tstar = np.zeros_like(rv)
        goodv = vv > 1e-12
        tstar[goodv] = -rv[goodv] / vv[goodv]
        tstar = np.clip(tstar, 0.0, dt)
        dx = r0x + v0x * tstar
        dy = r0y + v0y * tstar
        dz = r0z + v0z * tstar
        dmin = np.sqrt(dx * dx + dy * dy + dz * dz)
        valid = np.isfinite(dmin)
        # A pair may be flagged in several consecutive steps; keep the step
        # with the smallest linear miss.
        flagged = np.where(valid & (dmin < screen_km))
        if flagged[0].size == 0:
            continue
        by_star = {}
        for i, k in zip(flagged[0].tolist(), flagged[1].tolist()):
            d = float(dmin[i, k])
            prev = by_star.get(i)
            if prev is None or d < prev[0]:
                by_star[i] = (d, k, float(tstar[i, k]))
        for i, (d, k, ts) in by_star.items():
            out.append((i, j, k, d, ts))
    return out


def state_at(sat, t):
    jd, fr = jd_of(t)
    e, r, v = sat.sgp4(jd, fr)
    if e != 0:
        return None, None
    return np.array(r, dtype=np.float64), np.array(v, dtype=np.float64)


def refine_tca(sat_a, sat_b, t0, t_lo, t_hi, iters=8):
    """Iterate linear TCA from SGP4 states. Returns (tca, miss_km, rel_speed_kms) or None."""
    t = t0
    last = None
    for _ in range(iters):
        if t < t_lo:
            t = t_lo
        if t > t_hi:
            t = t_hi
        ra, va = state_at(sat_a, t)
        rb, vb = state_at(sat_b, t)
        if ra is None or rb is None:
            return None
        r = ra - rb
        v = va - vb
        miss = float(np.linalg.norm(r))
        speed = float(np.linalg.norm(v))
        last = (t, miss, speed)
        vv = float(np.dot(v, v))
        if vv < 1e-12:
            break
        dt = -float(np.dot(r, v)) / vv
        if abs(dt) < 0.05:
            t = t + timedelta(seconds=dt)
            ra, va = state_at(sat_a, t)
            rb, vb = state_at(sat_b, t)
            if ra is None or rb is None:
                break
            r = ra - rb
            v = va - vb
            last = (t, float(np.linalg.norm(r)), float(np.linalg.norm(v)))
            break
        t = t + timedelta(seconds=dt)
    return last


def altitudes_overlap(a, b, pad):
    ra, rb = a["radii"], b["radii"]
    if not ra or not rb:
        return True  # don't drop if we cannot tell
    # overlap if ranges [pe, ap] are within `pad`
    return not (ra[1] + pad < rb[0] or rb[1] + pad < ra[0])


def collapse_colocated(rows, dt_s=2.0, dm_km=1.0):
    """Keep one row when several 'other' objects meet the same Starlink
    at nearly the same time and miss (docked station modules, visiting
    vehicles). Prefer a measured envelope, then the lower NORAD id
    (ISS ZARYA 25544 and CSS TIANHE 48274 naturally win in their families).
    """
    if not rows:
        return rows, 0
    rows = sorted(rows, key=lambda r: (r["star_norad"], r["tca"], r["miss_km"]))
    used = [False] * len(rows)
    kept = []
    for i, r in enumerate(rows):
        if used[i]:
            continue
        cluster = [r]
        used[i] = True
        for j in range(i + 1, len(rows)):
            if used[j]:
                continue
            o = rows[j]
            if o["star_norad"] != r["star_norad"]:
                break
            if abs((o["tca"] - r["tca"]).total_seconds()) > dt_s:
                # later rows for this star may still be close in time if
                # the sort key is (star, tca); once tca drifts past dt, stop.
                if (o["tca"] - r["tca"]).total_seconds() > dt_s:
                    break
                continue
            if abs(o["miss_km"] - r["miss_km"]) <= dm_km:
                cluster.append(o)
                used[j] = True
        def rank(x):
            measured = 0 if (x.get("other_env_source") or "").startswith("measured") else 1
            return (measured, x["other_norad"], x["miss_km"])
        kept.append(min(cluster, key=rank))
    return kept, len(rows) - len(kept)


def envelope_stats(subset):
    envs = sorted(r["env_sum_km"] for r in subset if r.get("env_sum_km") is not None)
    if not envs:
        return {"n": 0}
    def pct(p):
        if len(envs) == 1:
            return envs[0]
        i = (p / 100) * (len(envs) - 1)
        lo, hi = int(i), int(round(i + 1e-12) if False else __import__("math").ceil(i) if i != int(i) else int(i))
        lo = int(__import__("math").floor(i)); hi = int(__import__("math").ceil(i))
        if lo == hi:
            return envs[lo]
        w = i - lo
        return envs[lo] * (1 - w) + envs[hi] * w
    return {
        "n": len(envs),
        "min_km": round(envs[0], 3),
        "p50_km": round(pct(50), 3),
        "p90_km": round(pct(90), 3),
        "max_km": round(envs[-1], 3),
        "n_env_ge_25": sum(1 for e in envs if e >= 25.0),
    }



def relabel_existing():
    """Re-refine TCA (millisecond precision), refresh envelopes, and collapse
    co-located modules, starting from an already-written approaches CSV.
    Skips the expensive 24 h grid. Used after a method tweak, or to fix a run.
    """
    import json
    if not os.path.exists(OUT_CSV) or not os.path.exists(OUT_JSON):
        raise SystemExit("no existing approaches CSV/JSON to relabel")
    with open(OUT_JSON, encoding="utf-8") as f:
        previous_summary = json.load(f)
    t_start = datetime.fromisoformat(previous_summary["window_start_utc"])
    if t_start.tzinfo is None:
        t_start = t_start.replace(tzinfo=timezone.utc)
    t_end = datetime.fromisoformat(previous_summary["window_end_utc"])
    if t_end.tzinfo is None:
        t_end = t_end.replace(tzinfo=timezone.utc)

    objects, meta = load_latest_gp()
    trust, envelope = load_trust()
    by_id = {}
    sats = {}
    for o in objects.values():
        try:
            sats[o["norad"]] = satrec(o["row"])
            by_id[o["norad"]] = o
        except Exception:
            continue

    raw_rows = []
    with open(OUT_CSV, encoding="utf-8") as f:
        for r in csv.DictReader(f):
            star_n = int(r["star_norad"]); oth_n = int(r["other_norad"])
            if star_n not in sats or oth_n not in sats:
                continue
            t_guess = datetime.fromisoformat(r["tca_utc"])
            if t_guess.tzinfo is None:
                t_guess = t_guess.replace(tzinfo=timezone.utc)
            refined = refine_tca(sats[star_n], sats[oth_n], t_guess, t_start, t_end)
            if refined is None:
                continue
            tca, miss, speed = refined
            if miss >= STORE_KM or not math.isfinite(miss):
                continue
            a, b = by_id[star_n], by_id[oth_n]
            env_a, src_a, grade_a, meas_a, age_a = envelope_for(a, tca, trust, envelope)
            env_b, src_b, grade_b, meas_b, age_b = envelope_for(b, tca, trust, envelope)
            if env_a is None or env_b is None:
                label, env_sum = "ENVELOPE_UNKNOWN", None
            else:
                env_sum = env_a + env_b
                label = "WITHIN_ENVELOPE" if miss < env_sum else "OUTSIDE_ENVELOPE"
            raw_rows.append({
                "tca_utc": tca.isoformat(timespec="milliseconds"),
                "tca": tca,
                "miss_km": round(miss, 3),
                "rel_speed_kms": round(speed, 3),
                "label": label,
                "env_sum_km": None if env_sum is None else round(env_sum, 3),
                "star_norad": a["norad"],
                "star_name": a["name"],
                "star_grade": grade_a or "",
                "star_err_km": None if meas_a is None else round(meas_a, 3),
                "star_env_km": None if env_a is None else round(env_a, 3),
                "star_env_source": src_a,
                "star_dtc": a["dtc"],
                "star_six_digit": a["six_digit"],
                "other_norad": b["norad"],
                "other_name": b["name"],
                "other_category": b["category"],
                "other_grade": grade_b or "",
                "other_err_km": None if meas_b is None else round(meas_b, 3),
                "other_env_km": None if env_b is None else round(env_b, 3),
                "other_env_source": src_b,
                "star_age_days_at_tca": round(age_a, 4),
                "other_age_days_at_tca": round(age_b, 4),
            })
    # unique pairs then co-located collapse
    best = {}
    for r in raw_rows:
        key = (r["star_norad"], r["other_norad"])
        earlier = best.get(key)
        if earlier is None or r["miss_km"] < earlier["miss_km"]:
            best[key] = r
    rows = sorted(best.values(), key=lambda r: (r["miss_km"], r["tca_utc"]))
    rows, n_colocated = collapse_colocated(rows)
    rows = sorted(rows, key=lambda r: (r["miss_km"], r["tca_utc"]))
    print(f"relabeled {len(raw_rows)} rows -> {len(rows)} after unique+collapse (removed colocated {n_colocated})")
    return rows, n_colocated, previous_summary, meta, t_start, t_end, trust, envelope


def write_outputs(rows, n_colocated, n_refine_fail, n_coarse, meta, t_start, t_end, extra=None):
    os.makedirs(DATA, exist_ok=True)
    with open(OUT_CSV, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS, extrasaction="ignore")
        w.writeheader()
        for r in rows:
            out = dict(r)
            out.pop("tca", None)
            out["star_dtc"] = "True" if r["star_dtc"] else "False"
            out["star_six_digit"] = "True" if r["star_six_digit"] else "False"
            for k in ("star_err_km", "star_env_km", "other_err_km", "other_env_km", "env_sum_km"):
                if out[k] is None:
                    out[k] = ""
            w.writerow(out)

    def count_le(limit):
        return [r for r in rows if r["miss_km"] < limit]

    def by_label(subset):
        d = {"WITHIN_ENVELOPE": 0, "OUTSIDE_ENVELOPE": 0, "ENVELOPE_UNKNOWN": 0}
        for r in subset:
            d[r["label"]] = d.get(r["label"], 0) + 1
        return d

    sub25 = count_le(REPORT_KM)
    sub10 = count_le(10.0)
    sub50 = count_le(STORE_KM)
    iss = [r for r in sub25 if "ISS" in (r["other_name"] or "").upper() or r["other_norad"] == 25544]
    dtc = [r for r in sub25 if r["star_dtc"]]
    by_cat = {}
    for r in sub25:
        by_cat[r["other_category"]] = by_cat.get(r["other_category"], 0) + 1

    def pack(r):
        return {
            "tca_utc": r["tca_utc"],
            "miss_km": r["miss_km"],
            "rel_speed_kms": r["rel_speed_kms"],
            "label": r["label"],
            "env_sum_km": r["env_sum_km"],
            "star_norad": r["star_norad"],
            "star_name": r["star_name"],
            "star_grade": r["star_grade"],
            "star_env_km": r["star_env_km"],
            "star_dtc": r["star_dtc"],
            "other_norad": r["other_norad"],
            "other_name": r["other_name"],
            "other_category": r["other_category"],
            "other_env_km": r["other_env_km"],
            "other_env_source": r["other_env_source"],
        }

    generated = utcnow()
    jst = generated.astimezone(timezone(timedelta(hours=9)))
    summary = {
        "project": "OpenSatTrust approaches (stage 2)",
        "generated_utc": generated.isoformat(timespec="seconds"),
        "generated_jst": jst.strftime("%Y-%m-%d %H:%M JST"),
        "window_start_utc": t_start.isoformat(timespec="milliseconds"),
        "window_end_utc": t_end.isoformat(timespec="milliseconds"),
        "window_hours": WINDOW_H,
        "coarse_step_s": STEP_S,
        "screen_km": SCREEN_KM,
        "report_km": REPORT_KM,
        "store_km": STORE_KM,
        "altitude_pad_km": ALT_PAD_KM,
        "snapshots": meta,
        "n_coarse_candidates": n_coarse,
        "n_refine_fail": n_refine_fail,
        "n_pairs_miss_lt_10km": len(sub10),
        "n_pairs_miss_lt_25km": len(sub25),
        "n_pairs_miss_lt_50km": len(sub50),
        "labels_lt_25km": by_label(sub25),
        "labels_lt_10km": by_label(sub10),
        "labels_lt_50km": by_label(sub50),
        "other_category_lt_25km": by_cat,
        "n_iss_lt_25km": len(iss),
        "n_dtc_starlink_lt_25km": len(dtc),
        "n_colocated_removed": n_colocated,
        "envelope_sum_lt_25km": envelope_stats(sub25),
        "envelope_sum_lt_10km": envelope_stats(sub10),
        "closest": pack(rows[0]) if rows else None,
        "closest25": [pack(r) for r in sub25[:25]],
        "iss_approaches_lt_25km": [pack(r) for r in iss[:10]],
        "method": (
            "Public GP only, SGP4. Coarse 60 s grid + linear-motion miss in each step; "
            "refine by iterating SGP4 and the linear TCA formula. Envelope at TCA is "
            "max(OpenSatTrust measured GP-vs-operator deviation, Starlink inlier P90 "
            "for the public-GP age at TCA). Objects without a measured deviation use "
            "the P90 estimate only (25 km floor when the public GP is 4+ days old). "
            "Co-located station modules / visiting vehicles that meet the same Starlink "
            "within 2 s and 1 km are counted once. Label WITHIN_ENVELOPE if miss < "
            "env(A)+env(B). No covariance, no collision probability, not operational CA."
        ),
        "disclaimer": (
            "Not for operational collision avoidance. A WITHIN_ENVELOPE label means "
            "the computed miss is smaller than the public-data error envelope, so "
            "public GP alone cannot tell whether the objects are truly that close. "
            "An OUTSIDE_ENVELOPE label is not a 'safe' claim. Personal research, "
            "unaffiliated with SpaceX, NASA, CelesTrak, or any employer."
        ),
        "credit": "Orbital data: CelesTrak GP (celestrak.org). No extra download; reuses the same daily snapshot.",
    }
    if extra:
        summary.update(extra)
    write_json(OUT_JSON, summary)
    lab = summary["labels_lt_25km"]
    print(
        f"<25 km: {len(sub25)}  (within {lab['WITHIN_ENVELOPE']}, "
        f"outside {lab['OUTSIDE_ENVELOPE']}, unknown {lab['ENVELOPE_UNKNOWN']}); "
        f"<10 km: {len(sub10)}; ISS <25 km: {len(iss)}"
    )
    if rows:
        c = rows[0]
        print(f"closest: {c['miss_km']} km  {c['star_name']} vs {c['other_name']}  {c['label']}  {c['tca_utc']}")
    print(f"wrote {OUT_CSV}")
    print(f"wrote {OUT_JSON}")


def main():
    # OST_WINDOW_START (ISO 8601, UTC) makes a re-run reproducible; default is now.
    ws = os.environ.get("OST_WINDOW_START")
    t_start = datetime.fromisoformat(ws) if ws else utcnow()
    if t_start.tzinfo is None:
        t_start = t_start.replace(tzinfo=timezone.utc)
    t_end = t_start + timedelta(hours=WINDOW_H)
    objects, meta = load_latest_gp()
    trust, envelope = load_trust()

    star_objs = [o for o in objects.values() if o["category"] == "starlink"]
    other_objs = [o for o in objects.values() if o["category"] != "starlink"]
    star_objs.sort(key=lambda o: o["norad"])
    other_objs.sort(key=lambda o: o["norad"])

    # Perigee/apogee prefilter: keep an 'other' if it overlaps at least one Starlink.
    # Then, when screening, we still check per pair? For speed, filter others first
    # against the union of Starlink radius ranges (expanded). Better: pair-level
    # mask after we have arrays — cheap. Compute a boolean matrix of overlap.
    print(f"catalog: {len(star_objs)} Starlink, {len(other_objs)} other (unique NORAD)")

    star_keep, star_sats = build_group(star_objs)
    oth_all, oth_sats_all = build_group(other_objs)
    n_init_dropped = (len(star_objs) - len(star_keep)) + (len(other_objs) - len(oth_all))
    print(f"sgp4 init ok: {len(star_keep)} Starlink, {len(oth_all)} other (dropped {n_init_dropped})")
    oth_keep, oth_sats = oth_all, oth_sats_all

    # Pair-level altitude overlap mask (n_star, n_other)
    overlap = np.zeros((len(star_keep), len(oth_keep)), dtype=bool)
    for j, b in enumerate(oth_keep):
        for i, a in enumerate(star_keep):
            if altitudes_overlap(a, b, ALT_PAD_KM):
                overlap[i, j] = True
    n_overlap_others = int(overlap.any(axis=0).sum())
    n_overlap_pairs = int(overlap.sum())
    print(f"altitude overlap (pad {ALT_PAD_KM:.0f} km): {n_overlap_pairs:,} pairs, {n_overlap_others} other objects")

    # Drop others that overlap no Starlink, to shrink propagation a little.
    keep_j = [j for j in range(len(oth_keep)) if overlap[:, j].any()]
    oth_keep = [oth_keep[j] for j in keep_j]
    oth_sats = [oth_sats[j] for j in keep_j]
    overlap = overlap[:, keep_j] if keep_j else overlap[:, 0:0]
    print(f"after dropping non-overlapping others: {len(oth_keep)}")

    n_steps = int(WINDOW_H * 3600 // STEP_S) + 1
    times = [t_start + timedelta(seconds=STEP_S * k) for k in range(n_steps)]
    print(f"propagating {len(star_keep)+len(oth_keep)} objects × {len(times)} times ({STEP_S}s grid, {WINDOW_H}h)…")

    star_r, star_v, star_ok = propagate(star_sats, times)
    oth_r, oth_v, oth_ok = propagate(oth_sats, times)
    n_star_fail = int((~star_ok).any(axis=1).sum())
    n_oth_fail = int((~oth_ok).any(axis=1).sum())
    print(f"propagation done (objects with any SGP4 fail in window: star {n_star_fail}, other {n_oth_fail})")

    # Zero-out (nan already) and skip non-overlapping pairs inside the screen loop
    # by passing only overlapping star indices per other — actually easier to
    # nan-mask star rows that don't overlap this other.
    raw = screen_pairs(star_r, star_v, oth_r, oth_v, STEP_S, SCREEN_KM, times, star_ok, oth_ok)
    # Apply altitude prefilter
    raw = [c for c in raw if overlap[c[0], c[1]]]
    print(f"coarse candidates (linear miss < {SCREEN_KM:.0f} km): {len(raw)}")

    rows = []
    n_refine_fail = 0
    for i, j, k, lin_miss, t_off in raw:
        t_guess = times[k] + timedelta(seconds=float(t_off))
        refined = refine_tca(star_sats[i], oth_sats[j], t_guess, t_start, t_end)
        if refined is None:
            n_refine_fail += 1
            continue
        tca, miss, speed = refined
        if not (t_start <= tca <= t_end) or miss >= STORE_KM or not math.isfinite(miss):
            continue
        a, b = star_keep[i], oth_keep[j]
        env_a, src_a, grade_a, meas_a, age_a = envelope_for(a, tca, trust, envelope)
        env_b, src_b, grade_b, meas_b, age_b = envelope_for(b, tca, trust, envelope)
        if env_a is None or env_b is None:
            label = "ENVELOPE_UNKNOWN"
            env_sum = None
        else:
            env_sum = env_a + env_b
            label = "WITHIN_ENVELOPE" if miss < env_sum else "OUTSIDE_ENVELOPE"
        rows.append({
            "tca_utc": tca.isoformat(timespec="milliseconds"),
            "tca": tca,
            "miss_km": round(miss, 3),
            "rel_speed_kms": round(speed, 3),
            "label": label,
            "env_sum_km": None if env_sum is None else round(env_sum, 3),
            "star_norad": a["norad"],
            "star_name": a["name"],
            "star_grade": grade_a or "",
            "star_err_km": None if meas_a is None else round(meas_a, 3),
            "star_env_km": None if env_a is None else round(env_a, 3),
            "star_env_source": src_a,
            "star_dtc": a["dtc"],
            "star_six_digit": a["six_digit"],
            "other_norad": b["norad"],
            "other_name": b["name"],
            "other_category": b["category"],
            "other_grade": grade_b or "",
            "other_err_km": None if meas_b is None else round(meas_b, 3),
            "other_env_km": None if env_b is None else round(env_b, 3),
            "other_env_source": src_b,
            "star_age_days_at_tca": round(age_a, 4),
            "other_age_days_at_tca": round(age_b, 4),
        })

    # Unique pair: keep the closest TCA if a pair appears twice (grid edge cases).
    best = {}
    for r in rows:
        key = (r["star_norad"], r["other_norad"])
        prev = best.get(key)
        if prev is None or r["miss_km"] < prev["miss_km"]:
            best[key] = r
    rows = sorted(best.values(), key=lambda r: (r["miss_km"], r["tca_utc"]))
    print(f"refined unique pairs with miss < {STORE_KM:.0f} km: {len(rows)} (refine fail {n_refine_fail})")
    rows, n_colocated = collapse_colocated(rows)
    rows = sorted(rows, key=lambda r: (r["miss_km"], r["tca_utc"]))
    print(f"after collapsing co-located station modules / visiting vehicles: {len(rows)} (removed {n_colocated})")

    os.makedirs(DATA, exist_ok=True)
    with open(OUT_CSV, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS, extrasaction="ignore")
        w.writeheader()
        for r in rows:
            out = dict(r)
            out.pop("tca", None)
            # DictWriter wants strings for bools consistently
            out["star_dtc"] = "True" if r["star_dtc"] else "False"
            out["star_six_digit"] = "True" if r["star_six_digit"] else "False"
            for k in ("star_err_km", "star_env_km", "other_err_km", "other_env_km", "env_sum_km"):
                if out[k] is None:
                    out[k] = ""
            w.writerow(out)

    def count_le(limit):
        return [r for r in rows if r["miss_km"] < limit]

    def by_label(subset):
        d = {"WITHIN_ENVELOPE": 0, "OUTSIDE_ENVELOPE": 0, "ENVELOPE_UNKNOWN": 0}
        for r in subset:
            d[r["label"]] = d.get(r["label"], 0) + 1
        return d

    sub25 = count_le(REPORT_KM)
    sub10 = count_le(10.0)
    sub50 = count_le(STORE_KM)
    iss = [r for r in sub25 if "ISS" in (r["other_name"] or "").upper() or r["other_norad"] == 25544]
    dtc = [r for r in sub25 if r["star_dtc"]]
    by_cat = {}
    for r in sub25:
        by_cat[r["other_category"]] = by_cat.get(r["other_category"], 0) + 1

    def pack(r):
        return {
            "tca_utc": r["tca_utc"],
            "miss_km": r["miss_km"],
            "rel_speed_kms": r["rel_speed_kms"],
            "label": r["label"],
            "env_sum_km": r["env_sum_km"],
            "star_norad": r["star_norad"],
            "star_name": r["star_name"],
            "star_grade": r["star_grade"],
            "star_env_km": r["star_env_km"],
            "star_dtc": r["star_dtc"],
            "other_norad": r["other_norad"],
            "other_name": r["other_name"],
            "other_category": r["other_category"],
            "other_env_km": r["other_env_km"],
            "other_env_source": r["other_env_source"],
        }

    generated = utcnow()
    jst = generated.astimezone(timezone(timedelta(hours=9)))
    summary = {
        "project": "OpenSatTrust approaches (stage 2)",
        "generated_utc": generated.isoformat(timespec="seconds"),
        "generated_jst": jst.strftime("%Y-%m-%d %H:%M JST"),
        "window_start_utc": t_start.isoformat(timespec="milliseconds"),
        "window_end_utc": t_end.isoformat(timespec="milliseconds"),
        "window_hours": WINDOW_H,
        "coarse_step_s": STEP_S,
        "screen_km": SCREEN_KM,
        "report_km": REPORT_KM,
        "store_km": STORE_KM,
        "altitude_pad_km": ALT_PAD_KM,
        "snapshots": meta,
        "n_starlink": len(star_keep),
        "n_other_in_catalog": len(other_objs),
        "n_other_overlapping_altitude": len(oth_keep),
        "n_sgp4_init_dropped": n_init_dropped,
        "n_coarse_candidates": len(raw),
        "n_refine_fail": n_refine_fail,
        "n_pairs_miss_lt_10km": len(sub10),
        "n_pairs_miss_lt_25km": len(sub25),
        "n_pairs_miss_lt_50km": len(sub50),
        "labels_lt_25km": by_label(sub25),
        "labels_lt_10km": by_label(sub10),
        "labels_lt_50km": by_label(sub50),
        "other_category_lt_25km": by_cat,
        "n_iss_lt_25km": len(iss),
        "n_dtc_starlink_lt_25km": len(dtc),
        "n_colocated_removed": n_colocated,
        "envelope_sum_lt_25km": envelope_stats(sub25),
        "envelope_sum_lt_10km": envelope_stats(sub10),
        "closest": pack(rows[0]) if rows else None,
        "closest25": [pack(r) for r in sub25[:25]],
        "iss_approaches_lt_25km": [pack(r) for r in iss[:10]],
        "method": (
            "Public GP only, SGP4. Coarse 60 s grid + linear-motion miss in each step; "
            "refine by iterating SGP4 and the linear TCA formula. Envelope at TCA is "
            "max(OpenSatTrust measured GP-vs-operator deviation, Starlink inlier P90 "
            "for the public-GP age at TCA). Objects without a measured deviation use "
            "the P90 estimate only. Label WITHIN_ENVELOPE if miss < env(A)+env(B). "
            "No covariance, no collision probability, not operational CA."
        ),
        "disclaimer": (
            "Not for operational collision avoidance. A WITHIN_ENVELOPE label means "
            "the computed miss is smaller than the public-data error envelope, so "
            "public GP alone cannot tell whether the objects are truly that close. "
            "An OUTSIDE_ENVELOPE label is not a 'safe' claim. Personal research, "
            "unaffiliated with SpaceX, NASA, CelesTrak, or any employer."
        ),
        "credit": "Orbital data: CelesTrak GP (celestrak.org). No extra download; reuses the same daily snapshot.",
    }
    write_json(OUT_JSON, summary)
    lab = summary["labels_lt_25km"]
    print(
        f"<25 km: {len(sub25)}  (within {lab['WITHIN_ENVELOPE']}, "
        f"outside {lab['OUTSIDE_ENVELOPE']}, unknown {lab['ENVELOPE_UNKNOWN']}); "
        f"<10 km: {len(sub10)}; ISS <25 km: {len(iss)}"
    )
    if rows:
        c = rows[0]
        print(f"closest: {c['miss_km']} km  {c['star_name']} vs {c['other_name']}  {c['label']}  {c['tca_utc']}")
    print(f"wrote {OUT_CSV}")
    print(f"wrote {OUT_JSON}")
    return 0


if __name__ == "__main__":
    if "--from-csv" in sys.argv:
        rows, n_colocated, previous_summary, meta, t_start, t_end, trust, envelope = relabel_existing()
        extra = {
            "n_starlink": previous_summary.get("n_starlink"),
            "n_other_in_catalog": previous_summary.get("n_other_in_catalog"),
            "n_other_overlapping_altitude": previous_summary.get("n_other_overlapping_altitude"),
            "n_sgp4_init_dropped": previous_summary.get("n_sgp4_init_dropped", 0),
            "relabeled_from_csv": True,
        }
        write_outputs(
            rows, n_colocated,
            n_refine_fail=previous_summary.get("n_refine_fail", 0),
            n_coarse=previous_summary.get("n_coarse_candidates", 0),
            meta=previous_summary.get("snapshots") or meta,
            t_start=t_start, t_end=t_end, extra=extra,
        )
        sys.exit(0)
    sys.exit(main())
