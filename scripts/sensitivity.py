#!/usr/bin/env python3
"""Re-run the METHODOLOGY.md checks on your own raw snapshots (never fetches).

Usage:  OST_RAW=data/raw python scripts/sensitivity.py 2026-11-30 2026-12-01
Each argument is a folder name under $OST_RAW (YYYY-MM-DD) holding one day's *_gp_* / *_sup_* files.
Prints: class shares under alternative thresholds, the thrust-like share of DIVERGED+UNUSABLE,
and (for two days) a decomposition of the TRUST-share change into age-mix vs within-age effects.
"""
import collections, os, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from ost import score  # noqa: E402

G = ["TRUST", "WATCH", "STALE", "DIVERGED", "UNUSABLE"]
VARIANTS = [("baseline", {}), ("trust_km=3", {"trust_km": 3}), ("trust_km=7", {"trust_km": 7}),
            ("trust_age=1.0d", {"trust_age_days": 1.0}), ("diverged=15", {"diverged_km": 15}),
            ("diverged=35", {"diverged_km": 35}), ("unusable=50", {"unusable_km": 50}),
            ("unusable=200", {"unusable_km": 200}), ("rel x3", {"rel_factor": 3}), ("rel off", {"rel_factor": 1e9}),
            ("stale=1.5d", {"stale_days": 1.5}), ("stale=3d", {"stale_days": 3})]
AGE = [(-99, 0, "GP newer"), (0, .125, "0-3h"), (.125, .5, "3-12h"), (.5, 1, "12-24h"), (1, 1.5, "1-1.5d"), (1.5, 2, "1.5-2d"), (2, 999, "2d+")]


def day(raw, d):
    tmp = tempfile.mkdtemp()
    os.symlink(os.path.abspath(os.path.join(raw, d)), os.path.join(tmp, d))
    gp, sup, _ = score.load_latest_maps([tmp])
    rows, _, _ = score.compare(gp, sup)
    env = score.build_envelope(rows)
    score.grade_rows(rows, env)
    return [r for r in rows if r["category"] == "starlink"], env


def main(days):
    raw = os.environ.get("OST_RAW", "data/raw")
    data = {d: day(raw, d) for d in days}
    print("variant          " + "".join(f"| {d}: " + " ".join(g[:4] for g in G) + " " for d in days))
    for name, kw in VARIANTS:
        line = f"{name:16s} "
        for d in days:
            st, env = data[d]
            c = collections.Counter(score.classify(r["err_km"], r["age_days"], env.get(r["age_bin"], {}).get("p50_km"), **kw) for r in st)
            line += "| " + " ".join(f"{100 * c[g] / len(st):5.1f}" for g in G) + " "
        print(line)
    for d in days:
        st, _ = data[d]
        bad = [r for r in st if r["grade"] in ("DIVERGED", "UNUSABLE")]
        tl = sum(r["motion"] != "consistent" for r in bad)
        print(f"{d}: DIVERGED+UNUSABLE {len(bad)}, thrust-like {tl} ({100 * tl / len(bad):.1f}%), "
              f"energy-consistent {len(bad) - tl}")
    if len(days) == 2:
        tabs = []
        for d in days:
            st, _ = data[d]
            t = {}
            for lo, hi, lab in AGE:
                rs = [r for r in st if lo <= r["age_days"] < hi]
                t[lab] = (len(rs) / len(st), sum(r["grade"] == "TRUST" for r in rs) / max(len(rs), 1))
            tabs.append(t)
        A, B = tabs
        ta = sum(w * p for w, p in A.values()); tb = sum(w * p for w, p in B.values())
        mix = sum(B[k][0] * A[k][1] for k in A); within = sum(A[k][0] * B[k][1] for k in A)
        print(f"TRUST {100 * ta:.2f}% -> {100 * tb:.2f}% (delta {100 * (tb - ta):+.2f} pts); "
              f"age-mix effect {100 * (mix - ta):+.2f}, within-age effect {100 * (within - ta):+.2f}")


if __name__ == "__main__":
    main(sys.argv[1:] or sorted(os.listdir(os.environ.get("OST_RAW", "data/raw"))))
