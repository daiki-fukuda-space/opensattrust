"""Score every object that has both a public GP and an operator SupGP.

For each satellite, take the latest public GP/TLE-equivalent (OMM/CSV) and the
latest operator-based Supplemental GP whose epoch had already occurred when the
file was fetched. Propagate the public GP with SGP4 to the SupGP epoch and
measure the 3-D distance (and radial / along-track / cross-track parts).

This is a consistency check of published orbits, not orbit determination and
not operational collision avoidance. "Truth" is the operator-based element set
at its own epoch (NASA for ISS, SpaceX for Starlink, via CelesTrak SupGP).

Classification is heuristic and fully documented in classify() below. We never
assert a maneuver or a collision risk.
"""
import csv, math, os, sys
from collections import defaultdict

from sgp4.api import Satrec
from sgp4 import omm

from common import (
    DATA, OSA_RAW, LOCAL_RAW, LEO_KM_PER_S, AGE_LABELS,
    utcnow, parse_epoch, jd_of, list_snapshots, latest_by_name,
    read_snapshot, percentile, age_bin, timing_s, write_json,
)

OUT_CSV = os.path.join(DATA, "trust_latest.csv")
OUT_JSON = os.path.join(DATA, "summary.json")

# Published-orbit comparison thresholds (km). 25 km is the "sobering" level
# T.S. Kelso has reported seeing thousands of GP-vs-SupGP cases exceed
# (CelesTrak / SMOPS 2026). 100 km is "do not use this public element for
# any timing or close-approach work."
THRESH_TRUST_KM = 5.0
THRESH_DIVERGED_KM = 25.0
THRESH_UNUSABLE_KM = 100.0
THRESH_STALE_DAYS = 2.0
INLIER_KM = 25.0  # envelope is estimated only from objects below this

FIELDS = [
    "norad", "name", "category", "six_digit", "dtc",
    "gp_epoch_utc", "sup_epoch_utc", "age_days", "age_bin",
    "err_km", "radial_km", "along_km", "cross_km", "timing_s",
    "sup_rms_km", "grade", "truth_source", "data_source",
]


def satrec(row):
    s = Satrec()
    omm.initialize(s, row)
    return s


def state(sat, jd, fr):
    e, r, v = sat.sgp4(jd, fr)
    return (r, v) if e == 0 else (None, None)


def ric(r_pred, r_true, v_true):
    d = [a - b for a, b in zip(r_pred, r_true)]

    def unit(x):
        n = math.sqrt(sum(c * c for c in x))
        return [c / n for c in x]

    R = unit(r_true)
    C = unit([
        r_true[1] * v_true[2] - r_true[2] * v_true[1],
        r_true[2] * v_true[0] - r_true[0] * v_true[2],
        r_true[0] * v_true[1] - r_true[1] * v_true[0],
    ])
    A = [C[1] * R[2] - C[2] * R[1], C[2] * R[0] - C[0] * R[2], C[0] * R[1] - C[1] * R[0]]
    dot = lambda a, b: sum(x * y for x, y in zip(a, b))
    return math.sqrt(dot(d, d)), dot(d, R), dot(d, A), dot(d, C)


def category_of(name, snap_name):
    n = (name or "").upper()
    if "STARLINK" in n:
        return "starlink"
    if snap_name == "iss" or "ISS" in n:
        return "station"
    return snap_name or "other"


def truth_source_of(cat, data_source):
    if cat == "station":
        return "NASA ISS ephemeris via CelesTrak SupGP"
    if cat == "starlink":
        return "SpaceX ephemeris via CelesTrak SupGP"
    return data_source or "CelesTrak SupGP"


def load_latest_maps():
    roots = [LOCAL_RAW, OSA_RAW]
    gp_snaps = latest_by_name(list_snapshots(roots, "gp"))
    sup_snaps = latest_by_name(list_snapshots(roots, "sup"))
    if not gp_snaps or not sup_snaps:
        raise SystemExit(f"no snapshots found under {roots}")

    gp = {}  # norad -> (epoch, row, snap_name, fetched)
    for s in gp_snaps:
        for row in read_snapshot(s["path"]):
            try:
                norad = int(row["NORAD_CAT_ID"])
                ep = parse_epoch(row["EPOCH"])
            except (KeyError, ValueError):
                continue
            prev = gp.get(norad)
            if prev is None or ep > prev[0]:
                gp[norad] = (ep, row, s["name"], s["fetched"])

    sup = {}  # norad -> (epoch, row, snap_name, fetched)
    fetch_times = {}
    for s in sup_snaps:
        fetch_times[s["name"]] = s["fetched"]
        for row in read_snapshot(s["path"]):
            try:
                norad = int(row["NORAD_CAT_ID"])
                ep = parse_epoch(row["EPOCH"])
            except (KeyError, ValueError):
                continue
            # Do not use a "future" segment as truth (ISS SupGP includes planned segments).
            if ep > s["fetched"]:
                continue
            prev = sup.get(norad)
            if prev is None or ep > prev[0]:
                sup[norad] = (ep, row, s["name"], s["fetched"])

    meta = {
        "gp_snapshots": [
            {"name": s["name"], "fetched_utc": s["fetched"].isoformat(timespec="seconds"), "path": s["path"]}
            for s in sorted(gp_snaps, key=lambda x: x["name"])
        ],
        "sup_snapshots": [
            {"name": s["name"], "fetched_utc": s["fetched"].isoformat(timespec="seconds"), "path": s["path"]}
            for s in sorted(sup_snaps, key=lambda x: x["name"])
        ],
        "n_gp": len(gp),
        "n_sup": len(sup),
    }
    return gp, sup, meta


def classify(err, age, p50):
    """Return a grade. Priority: UNUSABLE > DIVERGED > STALE > WATCH > TRUST.

    TRUST: error under 5 km, data younger than 1.5 days, and not worse than
           the age-bin 90th percentile of inliers (applied in the caller via p90
           only as documentation; the hard cap here is 5 km).
    WATCH: not the others — use with caution.
    STALE: public GP is 2+ days old (even if the error still looks modest).
    DIVERGED: error >= 25 km, or >= 5× the typical (inlier median) error of
              the same age bin and at least 10 km. Often a maneuver or a
              catalog that has not caught up. We do not assert which.
    UNUSABLE: error >= 100 km. Do not use this public element for timing
              or close-approach work.
    """
    if err >= THRESH_UNUSABLE_KM:
        return "UNUSABLE"
    if err >= THRESH_DIVERGED_KM or (p50 is not None and err >= max(10.0, 5 * p50)):
        return "DIVERGED"
    if age >= THRESH_STALE_DAYS:
        return "STALE"
    if err <= THRESH_TRUST_KM and age < 1.5:
        return "TRUST"
    return "WATCH"


def main():
    gp, sup, meta = load_latest_maps()
    common = sorted(set(gp) & set(sup))
    raw_rows = []
    n_fail = 0

    for norad in common:
        ep_p, row_p, gp_name, _ = gp[norad]
        ep_t, row_t, sup_name, _ = sup[norad]
        age = (ep_t - ep_p).total_seconds() / 86400.0
        # Public GP newer than the operator set: still compare at the operator
        # epoch (propagate GP backward a short way). Age will be slightly negative.
        name = row_p.get("OBJECT_NAME") or row_t.get("OBJECT_NAME") or ""
        cat = category_of(name, sup_name if sup_name != "iss" else "stations")
        try:
            rms = float(row_t.get("RMS") or "nan")
        except ValueError:
            rms = float("nan")
        try:
            sp = satrec(row_p)
            st = satrec(row_t)
        except Exception:
            n_fail += 1
            continue
        jd, fr = jd_of(ep_t)
        rt, vt = state(st, jd, fr)
        rp, _ = state(sp, jd, fr)
        if rt is None or rp is None:
            n_fail += 1
            continue
        err, rad, along, cross = ric(rp, rt, vt)
        bidx, blabel = age_bin(max(age, 0.0) if age >= 0 else 0.0)
        if age < 0:
            blabel = "GP newer"
            bidx = -1
        raw_rows.append({
            "norad": norad,
            "name": name,
            "category": cat,
            "six_digit": norad >= 100000,
            "dtc": "[DTC]" in name.upper() or "[DTC]" in name,
            "gp_epoch_utc": ep_p.isoformat(timespec="seconds"),
            "sup_epoch_utc": ep_t.isoformat(timespec="seconds"),
            "age_days": round(age, 4),
            "age_bin": blabel,
            "age_bin_idx": bidx,
            "err_km": round(err, 4),
            "radial_km": round(rad, 4),
            "along_km": round(along, 4),
            "cross_km": round(cross, 4),
            "timing_s": timing_s(err),
            "sup_rms_km": None if rms != rms else round(rms, 4),
            "truth_source": truth_source_of(cat, row_t.get("DATA_SOURCE")),
            "data_source": row_t.get("DATA_SOURCE") or "",
        })

    # Inlier envelope per age bin (objects with err < 25 km).
    by_bin = defaultdict(list)
    for r in raw_rows:
        if r["age_bin_idx"] >= 0 and r["err_km"] < INLIER_KM:
            by_bin[r["age_bin"]].append(r["err_km"])
    envelope = {}
    for label in AGE_LABELS + ["GP newer"]:
        vals = sorted(by_bin.get(label, []))
        envelope[label] = {
            "n_inliers": len(vals),
            "p50_km": None if not vals else round(percentile(vals, 50), 3),
            "p90_km": None if not vals else round(percentile(vals, 90), 3),
        }

    for r in raw_rows:
        p50 = envelope.get(r["age_bin"], {}).get("p50_km")
        r["grade"] = classify(r["err_km"], r["age_days"], p50)

    raw_rows.sort(key=lambda r: (-r["err_km"], r["norad"]))

    os.makedirs(DATA, exist_ok=True)
    with open(OUT_CSV, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS, extrasaction="ignore")
        w.writeheader()
        w.writerows(raw_rows)

    def stats(rows):
        if not rows:
            return {"n": 0}
        errs = sorted(r["err_km"] for r in rows)
        grades = defaultdict(int)
        for r in rows:
            grades[r["grade"]] += 1
        return {
            "n": len(rows),
            "p50_km": round(percentile(errs, 50), 3),
            "p90_km": round(percentile(errs, 90), 3),
            "p99_km": round(percentile(errs, 99), 3),
            "max_km": round(errs[-1], 3),
            "max_name": next(r["name"] for r in rows if r["err_km"] == errs[-1]),
            "max_norad": next(r["norad"] for r in rows if r["err_km"] == errs[-1]),
            "grades": dict(grades),
        }

    star = [r for r in raw_rows if r["category"] == "starlink"]
    dtc = [r for r in raw_rows if r["dtc"]]
    six = [r for r in raw_rows if r["six_digit"]]
    bad = [r for r in raw_rows if r["grade"] in ("DIVERGED", "UNUSABLE")]
    stale = [r for r in raw_rows if r["grade"] == "STALE"]

    generated = utcnow()
    summary = {
        "project": "OpenSatTrust",
        "generated_utc": generated.isoformat(timespec="seconds"),
        "generated_jst": generated.astimezone(__import__("datetime").timezone(__import__("datetime").timedelta(hours=9))).strftime("%Y-%m-%d %H:%M JST"),
        "method": "Propagate latest public GP (SGP4/OMM) to the epoch of the latest operator SupGP whose epoch had already occurred at fetch time. Compare TEME positions. Truth = published operator orbit, not a measured position.",
        "thresholds_km": {
            "trust": THRESH_TRUST_KM,
            "diverged": THRESH_DIVERGED_KM,
            "unusable": THRESH_UNUSABLE_KM,
            "stale_days": THRESH_STALE_DAYS,
        },
        "leo_km_per_s_for_timing_analogy": LEO_KM_PER_S,
        "snapshots": meta,
        "n_compared": len(raw_rows),
        "n_sgp4_failed": n_fail,
        "n_common_ids": len(common),
        "all": stats(raw_rows),
        "starlink": stats(star),
        "starlink_dtc": stats(dtc),
        "six_digit": stats(six),
        "station": stats([r for r in raw_rows if r["category"] == "station"]),
        "n_diverged_or_unusable": len(bad),
        "n_stale": len(stale),
        "n_dtc_bad": sum(1 for r in dtc if r["grade"] in ("DIVERGED", "UNUSABLE")),
        "envelope_inliers_err_lt_25km": envelope,
        "worst20": [
            {
                "norad": r["norad"], "name": r["name"], "grade": r["grade"],
                "err_km": r["err_km"], "age_days": r["age_days"],
                "along_km": r["along_km"], "dtc": r["dtc"], "six_digit": r["six_digit"],
                "timing_s": r["timing_s"],
            }
            for r in raw_rows[:20]
        ],
        "credit": "Orbital data: CelesTrak GP and Supplemental GP (celestrak.org). Starlink operator ephemerides originate from SpaceX's public repository and are fitted to SGP4 by CelesTrak. This project is independent and unaffiliated with SpaceX, NASA, CelesTrak, or any employer.",
        "disclaimer": "Not for operational collision avoidance. No covariance, no collision probability, no maneuver assertion. Personal research using only public data.",
    }
    write_json(OUT_JSON, summary)

    g = summary["starlink"]["grades"]
    print(f"compared {len(raw_rows)} objects (Starlink {len(star)}, DTC {len(dtc)}, 6-digit {len(six)}; sgp4 fail {n_fail})")
    print(f"Starlink grades: {dict(g)}")
    print(f"Starlink median {summary['starlink']['p50_km']} km, p90 {summary['starlink']['p90_km']} km, max {summary['starlink']['max_km']} km ({summary['starlink']['max_name']})")
    print(f"wrote {OUT_CSV}")
    print(f"wrote {OUT_JSON}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
