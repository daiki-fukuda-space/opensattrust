"""Score every object that has both a public GP and an operator SupGP.

For each satellite, take the latest public GP/TLE-equivalent (OMM/CSV) and the
latest operator-based Supplemental GP whose epoch had already occurred when the
file was fetched. Propagate the public GP with SGP4 to the SupGP epoch and
measure the 3-D distance (and radial / along-track / cross-track parts).

This is a consistency check of published orbits, not orbit determination and
not operational collision avoidance. The reference is the operator-based element set
at its own epoch (NASA for ISS, SpaceX for Starlink, via CelesTrak SupGP). It is the
operator's own model, NOT ground truth: we measure public-vs-operator disagreement.

Classification is heuristic and fully documented in classify() below. We never
assert a maneuver or a collision risk.
"""
import csv, math, os, sys
from collections import defaultdict

from sgp4.api import Satrec
from sgp4 import omm

try:  # package style (python -m ost.score, pytest) ...
    from .common import (
        DATA, OSA_RAW, LOCAL_RAW, LEO_KM_PER_S, AGE_LABELS, ISS_NORAD, MAX_FETCH_SKEW_H,
        utcnow, parse_epoch, jd_of, list_snapshots, latest_by_name,
        read_snapshot, percentile, age_bin, timing_s, timing_signed_s, write_json,
    )
    from .satcat import ensure_satcat, exclude_decayed
except ImportError:  # ... or plain script (cd ost && python score.py)
    from common import (
        DATA, OSA_RAW, LOCAL_RAW, LEO_KM_PER_S, AGE_LABELS, ISS_NORAD, MAX_FETCH_SKEW_H,
        utcnow, parse_epoch, jd_of, list_snapshots, latest_by_name,
        read_snapshot, percentile, age_bin, timing_s, timing_signed_s, write_json,
    )
    from satcat import ensure_satcat, exclude_decayed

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
THRESH_TRUST_AGE_DAYS = 1.5
REL_FACTOR = 5.0      # DIVERGED if err >= REL_FACTOR x same-age-bin inlier median ...
REL_FLOOR_KM = 10.0   # ... and at least this many km
DA_NOISE_KM = 0.3     # |change of mean semi-major axis| below this is fit noise (~3.5 robust sigma of fresh pairs; METHODOLOGY.md)
INLIER_KM = 25.0
SUPGP_MAX_RMS_KM = 1.0  # SupGP fit RMS above this: reference itself is a poor SGP4 fit (flag, exclude from envelope)  # envelope is estimated only from objects below this

FIELDS = [
    "norad", "name", "category", "six_digit", "dtc",
    "gp_epoch_utc", "sup_epoch_utc", "age_days", "age_bin",
    "err_km", "radial_km", "along_km", "cross_km", "along_arc_km", "timing_s",
    "sup_rms_km", "ref_poor_fit", "grade", "da_km", "motion", "truth_source", "data_source",
    "timing_signed_s",  # additive: signed along-track timing; + = public orbit ahead of operator orbit (early)
]


def defaultdict_count(it):
    d = defaultdict(int)
    for x in it:
        d[x] += 1
    return d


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


def along_arc_km(r_pred, r_true, v_true):
    """Signed along-track error measured as an ARC: the in-plane phase angle between the predicted
    and reference positions times the reference radius. Equals the linear along-track component
    for small errors, but stays meaningful when the two positions are far apart on the orbit
    (a 12,000 km chord is ~120 deg of phase; its linear projection badly understates the delay)."""
    dot = lambda a, b: sum(x * y for x, y in zip(a, b))
    n = lambda x: math.sqrt(dot(x, x))
    C = [r_true[1] * v_true[2] - r_true[2] * v_true[1],
         r_true[2] * v_true[0] - r_true[0] * v_true[2],
         r_true[0] * v_true[1] - r_true[1] * v_true[0]]
    cn = n(C); C = [c / cn for c in C]
    k = dot(r_pred, C)
    p = [a - k * c for a, c in zip(r_pred, C)]           # predicted position projected into the plane
    R = [c / n(r_true) for c in r_true]
    A = [C[1] * R[2] - C[2] * R[1], C[2] * R[0] - C[0] * R[2], C[0] * R[1] - C[1] * R[0]]
    ang = math.atan2(dot(p, A), dot(p, R))
    return ang * n(r_true)


def category_of(name, snap_name, norad=None):
    n = (name or "").upper()
    if "STARLINK" in n:
        return "starlink"
    if norad == ISS_NORAD or snap_name in ("iss", "stations"):
        return "station"
    return snap_name or "other"


def truth_source_of(cat, data_source):
    if cat == "station":
        return "NASA ISS ephemeris via CelesTrak SupGP"
    if cat == "starlink":
        return "SpaceX ephemeris via CelesTrak SupGP"
    return data_source or "CelesTrak SupGP"


def load_latest_maps(roots=None):
    roots = roots or [LOCAL_RAW, OSA_RAW]
    gp_snaps = latest_by_name(list_snapshots(roots, "gp"))
    sup_snaps = latest_by_name(list_snapshots(roots, "sup"))
    if not gp_snaps or not sup_snaps:
        raise SystemExit(f"no snapshots found under {roots}")

    n_bad = {"gp": 0, "sup": 0}
    gp = {}  # norad -> (epoch, row, snap_name, fetched)
    for s in gp_snaps:
        for row in read_snapshot(s["path"]):
            try:
                norad = int(row["NORAD_CAT_ID"])
                ep = parse_epoch(row["EPOCH"])
            except (KeyError, ValueError):
                n_bad["gp"] += 1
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
                n_bad["sup"] += 1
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
        "n_malformed_rows_skipped": n_bad,
    }
    if n_bad["gp"] or n_bad["sup"]:
        print(f"WARNING: skipped malformed rows (no NORAD id or epoch): {n_bad}")
    times = [s["fetched"] for s in gp_snaps + sup_snaps]
    skew_h = (max(times) - min(times)).total_seconds() / 3600.0
    meta["fetch_skew_hours"] = round(skew_h, 2)
    if skew_h > MAX_FETCH_SKEW_H:
        print(f"WARNING: GP and SupGP snapshots were fetched {skew_h:.1f} h apart "
              f"(> {MAX_FETCH_SKEW_H} h); ages and errors may be distorted")
    return gp, sup, meta


def classify(err, age, p50, trust_km=None, diverged_km=None, unusable_km=None,
             stale_days=None, trust_age_days=None, rel_factor=None, rel_floor_km=None):
    """Return a grade. Priority: UNUSABLE > DIVERGED > STALE > WATCH > TRUST.

    TRUST: error <= 5 km and public GP younger than 1.5 days. (No other condition;
           see METHODOLOGY.md for why each number is where it is.)
    WATCH: not the others — use with caution.
    STALE: public GP is 2+ days old (even if the error still looks modest).
    DIVERGED: error >= 25 km, or >= 5× the typical (inlier median) error of
              the same age bin and at least 10 km. Often a maneuver or a
              catalog that has not caught up. We do not assert which.
    UNUSABLE: error >= 100 km. Do not use this public element for timing
              or close-approach work.
    """
    trust_km = THRESH_TRUST_KM if trust_km is None else trust_km
    diverged_km = THRESH_DIVERGED_KM if diverged_km is None else diverged_km
    unusable_km = THRESH_UNUSABLE_KM if unusable_km is None else unusable_km
    stale_days = THRESH_STALE_DAYS if stale_days is None else stale_days
    trust_age_days = THRESH_TRUST_AGE_DAYS if trust_age_days is None else trust_age_days
    rel_factor = REL_FACTOR if rel_factor is None else rel_factor
    rel_floor_km = REL_FLOOR_KM if rel_floor_km is None else rel_floor_km
    if err >= unusable_km:
        return "UNUSABLE"
    if err >= diverged_km or (p50 is not None and err >= max(rel_floor_km, rel_factor * p50)):
        return "DIVERGED"
    if age >= stale_days:
        return "STALE"
    if err <= trust_km and age < trust_age_days:
        return "TRUST"
    return "WATCH"


def compare(gp, sup):
    """Propagate each public GP to its operator SupGP epoch; return (rows, n_fail, common_ids)."""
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
        cat = category_of(name, sup_name, norad)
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
        speed = math.sqrt(sum(c * c for c in vt))
        arc = along_arc_km(rp, rt, vt)
        bidx, blabel = age_bin(max(age, 0.0) if age >= 0 else 0.0)
        if age < 0:
            blabel = "GP newer"
            bidx = -1
        raw_rows.append({
            "norad": norad,
            "name": name,
            "category": cat,
            "six_digit": norad >= 100000,
            "dtc": "[DTC]" in name.upper(),
            "gp_epoch_utc": ep_p.isoformat(timespec="seconds"),
            "sup_epoch_utc": ep_t.isoformat(timespec="seconds"),
            "age_days": round(age, 4),
            "age_bin": blabel,
            "age_bin_idx": bidx,
            "err_km": round(err, 4),
            "radial_km": round(rad, 4),
            "along_km": round(along, 4),
            "cross_km": round(cross, 4),
            "along_arc_km": round(arc, 4),
            "timing_s": timing_s(arc, speed),
            "timing_signed_s": timing_signed_s(arc, speed),
            "sup_rms_km": None if rms != rms else round(rms, 4),
            # CelesTrak: RMS (km) of CelesTrak's SGP4 fit to the operator ephemeris (~6-8 h span).
            "ref_poor_fit": rms == rms and rms > SUPGP_MAX_RMS_KM,
            "truth_source": truth_source_of(cat, row_t.get("DATA_SOURCE")),
            "data_source": row_t.get("DATA_SOURCE") or "",
        })

        raw_rows[-1].update(energy_change(sp, st, jd, fr, age))
    return raw_rows, n_fail, common


def energy_change(sp, st, jd, fr, age):
    """Did the orbit's energy change between the two epochs, beyond what drag can do?

    Uses SGP4 *mean* semi-major axis a (the quantity that sets orbital period). We compare the
    operator orbit at its epoch with the public GP *at the GP's own epoch* (no drag applied), so
    `da_km` is the change of a from the earlier epoch to the later one. First principles:
      * natural drag can only LOWER an orbit, and not faster than drag_ceiling_km_day(h);
      * so  da > +DA_NOISE_KM                         -> "raised"   (only thrust can do that)
            da < -(DA_NOISE_KM + ceiling * |age|)      -> "lowered_faster_than_drag"
            otherwise                                  -> "consistent" (with drag / fit noise).
    Both non-"consistent" labels are reported together as *thrust-like*. This is a heuristic;
    we never assert that a maneuver happened. `da_gp_model_km` is the decay the public GP's own
    drag term (B*) predicts over the same interval; `da_unmodeled_km` = operator minus GP
    propagated, i.e. the energy change the public GP did not predict (it drives along-track error)."""
    try:
        R = st.radiusearthkm
        sp.sgp4(sp.jdsatepoch, sp.jdsatepochF); a_gp0 = sp.am
        sp.sgp4(jd, fr); a_gp_t = sp.am
        st.sgp4(jd, fr); a_op = st.am
    except AttributeError:
        return {"da_km": None, "motion": "unknown"}
    da = (a_op - a_gp0) * R if age >= 0 else (a_gp0 - a_op) * R   # later epoch minus earlier
    h = a_op * R - R
    span = abs(age)
    if da > DA_NOISE_KM:
        motion = "raised"
    elif da < -(DA_NOISE_KM + drag_ceiling_km_day(h) * span):
        motion = "lowered_faster_than_drag"
    else:
        motion = "consistent"
    return {"da_km": round(da, 4), "da_gp_model_km": round((a_gp_t - a_gp0) * R, 4),
            "da_unmodeled_km": round((a_op - a_gp_t) * R, 4), "mean_alt_km": round(h, 1),
            "motion": motion}


def drag_ceiling_km_day(h):
    """Generous upper bound on natural decay (km/day) at mean altitude h km (same heuristic as the
    box-side re-entry ledger): ~0.5 km/day at 500 km, density scale height 60 km."""
    return 0.5 * math.exp((500.0 - h) / 60.0)


def build_envelope(raw_rows, inlier_km=None):
    inlier_km = INLIER_KM if inlier_km is None else inlier_km
    # Inlier envelope per age bin (objects with err < 25 km).
    by_bin = defaultdict(list)
    for r in raw_rows:
        if r["age_bin_idx"] >= 0 and r["err_km"] < inlier_km and not r.get("ref_poor_fit"):
            by_bin[r["age_bin"]].append(r["err_km"])
    envelope = {}
    for label in AGE_LABELS + ["GP newer"]:
        vals = sorted(by_bin.get(label, []))
        envelope[label] = {
            "n_inliers": len(vals),
            "p50_km": None if not vals else round(percentile(vals, 50), 3),
            "p90_km": None if not vals else round(percentile(vals, 90), 3),
        }

    return envelope


def grade_rows(raw_rows, envelope, **th):
    for r in raw_rows:
        p50 = envelope.get(r["age_bin"], {}).get("p50_km")
        r["grade"] = classify(r["err_km"], r["age_days"], p50, **th)
    return raw_rows


def main():
    gp, sup, meta = load_latest_maps()
    decayed, satcat_meta = ensure_satcat()
    n_common_before = len(set(gp) & set(sup))
    n_excluded = len((set(gp) & set(sup)) & decayed)
    gp, n_gp_drop = exclude_decayed(gp, decayed)
    sup, n_sup_drop = exclude_decayed(sup, decayed)
    if n_excluded:
        print(f"WARNING: excluded {n_excluded} decayed object(s) with a SATCAT DECAY_DATE "
              f"(GP dropped {n_gp_drop}, SupGP dropped {n_sup_drop}) before comparison")
    elif satcat_meta.get("status") != "ok":
        print(f"WARNING: SATCAT filter not applied ({satcat_meta.get('status')}: "
              f"{satcat_meta.get('warning')})")
    raw_rows, n_fail, common = compare(gp, sup)
    envelope = build_envelope(raw_rows)
    grade_rows(raw_rows, envelope)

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
        "method": "Propagate latest public GP (SGP4/OMM) to the epoch of the latest operator SupGP whose epoch had already occurred at fetch time. Compare TEME positions. Reference = published operator orbit (operator's model), not a measured position and not ground truth.",
        "thresholds_km": {
            "trust": THRESH_TRUST_KM,
            "diverged": THRESH_DIVERGED_KM,
            "unusable": THRESH_UNUSABLE_KM,
            "stale_days": THRESH_STALE_DAYS,
            "trust_age_days": THRESH_TRUST_AGE_DAYS,
            "relative_factor": REL_FACTOR,
            "relative_floor_km": REL_FLOOR_KM,
        },
        "timing_s_definition": "|along-track arc (in-plane phase angle x radius)| / |operator velocity| = seconds early/late; the 3-D error is NOT used",
        "timing_signed_s_definition": "along-track arc / |operator velocity|; positive = the public orbit puts the satellite ahead of the operator orbit along its motion (predicts it EARLY), negative = behind (LATE); |timing_signed_s| = timing_s",
        "reference_premise": "Reference = operator-based SupGP (the operator's own SGP4-fitted model), not ground truth. err_km measures public-vs-operator disagreement.",
        "snapshots": meta,
        "n_compared": len(raw_rows),
        "n_sgp4_failed": n_fail,
        "n_common_ids": n_common_before,
        "n_objects_excluded_decayed": n_excluded,
        "satcat_status": satcat_meta.get("status"),
        "satcat_fetched_utc": satcat_meta.get("fetched_utc"),
        "all": stats(raw_rows),
        "starlink": stats(star),
        "starlink_dtc": stats(dtc),
        "six_digit": stats(six),
        "station": stats([r for r in raw_rows if r["category"] == "station"]),
        "n_diverged_or_unusable": len(bad),
        "n_stale": len(stale),
        "n_dtc_bad": sum(1 for r in dtc if r["grade"] in ("DIVERGED", "UNUSABLE")),
        "envelope_inliers_err_lt_25km": envelope,
        "n_ref_poor_fit": sum(1 for r in raw_rows if r.get("ref_poor_fit")),
        "motion_thrust_like": {
            "definition": "change of SGP4 mean semi-major axis between GP and SupGP epochs: raised (> +%.2f km) or lowered faster than drag; heuristic, not a maneuver assertion" % DA_NOISE_KM,
            "starlink": dict(sorted(defaultdict_count((r["motion"] for r in star)).items())),
            "starlink_diverged_or_unusable": dict(sorted(defaultdict_count((r["motion"] for r in star if r["grade"] in ("DIVERGED", "UNUSABLE"))).items())),
        },
        "worst20": [
            {
                "norad": r["norad"], "name": r["name"], "grade": r["grade"],
                "err_km": r["err_km"], "age_days": r["age_days"],
                "along_km": r["along_km"], "dtc": r["dtc"], "six_digit": r["six_digit"],
                "timing_s": r["timing_s"], "timing_signed_s": r["timing_signed_s"],
            }
            for r in raw_rows[:20]
        ],
        "credit": "Orbital data: CelesTrak GP and Supplemental GP (celestrak.org). Decayed-object filter: CelesTrak SATCAT (celestrak.org/pub/satcat.csv). Starlink operator ephemerides originate from SpaceX's public repository and are fitted to SGP4 by CelesTrak. This project is independent and unaffiliated with SpaceX, NASA, CelesTrak, or any employer.",
        "disclaimer": "Not for operational collision avoidance. No covariance, no collision probability, no maneuver assertion. Personal research using only public data.",
    }
    write_json(OUT_JSON, summary)

    g = summary["starlink"]["grades"]
    print(f"compared {len(raw_rows)} objects (Starlink {len(star)}, DTC {len(dtc)}, 6-digit {len(six)}; sgp4 fail {n_fail}; excluded decayed {n_excluded})")
    print(f"Starlink grades: {dict(g)}")
    print(f"Starlink median {summary['starlink']['p50_km']} km, p90 {summary['starlink']['p90_km']} km, max {summary['starlink']['max_km']} km ({summary['starlink']['max_name']})")
    print(f"wrote {OUT_CSV}")
    print(f"wrote {OUT_JSON}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
