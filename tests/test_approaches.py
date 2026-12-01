import math
from datetime import datetime, timedelta, timezone

import numpy as np
from sgp4.api import Satrec, WGS72

from ost import approaches as A

T0 = datetime(2026, 12, 1, tzinfo=timezone.utc)


def _row(star, other, tca_s, miss, src="age_bin_p90_estimated"):
    return {"star_norad": star, "other_norad": other, "tca": T0 + timedelta(seconds=tca_s),
            "miss_km": miss, "other_env_source": src}


def test_collapse_colocated_keeps_one_per_cluster():
    rows = [_row(1, 25544, 100.0, 5.0, "measured_or_age_p90"), _row(1, 49044, 100.8, 5.4),
            _row(1, 25575, 101.5, 5.9),               # within 2 s and 1 km of the first -> same cluster
            _row(1, 30000, 400.0, 5.0),                # far in time -> separate
            _row(2, 49044, 100.0, 5.0)]                # other Starlink -> separate
    kept, n = A.collapse_colocated(rows, 2.0, 1.0)
    assert n == 2 and len(kept) == 3
    assert any(r["other_norad"] == 25544 and r["star_norad"] == 1 for r in kept)   # measured envelope wins


def test_collapse_respects_miss_tolerance():
    kept, n = A.collapse_colocated([_row(1, 10, 0.0, 5.0), _row(1, 11, 0.5, 7.0)], 2.0, 1.0)
    assert n == 0 and len(kept) == 2


def test_overlap_mask_matches_scalar():
    rng = np.random.default_rng(1)
    def obj(pe, ap):
        return {"radii": (pe, ap)}
    stars = [obj(*sorted(rng.uniform(6600, 7200, 2))) for _ in range(40)] + [{"radii": None}]
    others = [obj(*sorted(rng.uniform(6600, 7600, 2))) for _ in range(30)]
    m = A.overlap_mask(stars, others, 80.0)
    for i, a in enumerate(stars):
        for j, b in enumerate(others):
            assert m[i, j] == A.altitudes_overlap(a, b, 80.0)


def test_linear_dmin():
    d, t = A.linear_dmin_and_t(np.array([[-10.0, 1.0, 0.0]]), np.array([[1.0, 0.0, 0.0]]), 60.0)
    assert math.isclose(d[0], 1.0) and math.isclose(t[0], 10.0)


def _sat(incl, raan, ma, ecc=0.0001):
    s = Satrec()
    s.sgp4init(WGS72, "i", 1, 27359.0, 0.0, 0.0, 0.0, ecc, 0.0, math.radians(incl), math.radians(ma),
               15.2 * 2 * math.pi / 1440.0, math.radians(raan))
    return s


def _brute_tca(a, b, t_lo, t_hi, step=0.01):
    best = (None, 1e18)
    t = t_lo
    while t <= t_hi:
        ra, _ = A.state_at(a, t); rb, _ = A.state_at(b, t)
        d = float(np.linalg.norm(ra - rb))
        if d < best[1]:
            best = (t, d)
        t += timedelta(seconds=step)
    return best


def test_refine_tca_synthetic_crossing():
    # Same circular orbit size, inclinations 53 and 97.6 deg: the planes cross, so the two satellites
    # meet near a node. Find the true TCA by brute force at 10 ms, then check refine_tca.
    a = _sat(53.0, 10.0, 0.0)
    b = _sat(97.6, 10.0, 0.0)
    t_lo = datetime(2026, 12, 25, tzinfo=timezone.utc)   # near the 27359 epoch (2024-ish base) irrelevant
    t_lo = datetime.fromtimestamp((a.jdsatepoch + a.jdsatepochF - 2440587.5) * 86400, tz=timezone.utc)
    t_hi = t_lo + timedelta(seconds=120)
    t_true, d_true = _brute_tca(a, b, t_lo, t_hi)
    guess = t_true + timedelta(seconds=20)
    tca, miss, speed, conv = A.refine_tca(a, b, guess, t_lo, t_hi)
    assert conv
    assert abs((tca - t_true).total_seconds()) < 0.02
    assert abs(miss - d_true) < 0.01                       # 10 m
    assert speed > 1.0


def test_refine_reports_non_convergence():
    a = _sat(53.0, 10.0, 0.0); b = _sat(97.6, 10.0, 0.0)
    t_lo = datetime.fromtimestamp((a.jdsatepoch + a.jdsatepochF - 2440587.5) * 86400, tz=timezone.utc)
    out = A.refine_tca(a, b, t_lo + timedelta(seconds=1500), t_lo, t_lo + timedelta(seconds=3000), iters=1)
    assert out is not None and out[3] is False


def test_envelope_fallback_floor():
    env = {"0–3h": {"p90_km": 5.0}, "3–12h": {"p90_km": 7.0}, "12–24h": {"p90_km": 14.0},
           "1–2d": {"p90_km": 21.0}, "2–4d": {"p90_km": 19.0}}
    assert A.p90_for_age(0.1, env) == (5.0, "0–3h")
    assert A.p90_for_age(3.0, env) == (19.0, "2–4d")
    v, lab = A.p90_for_age(5.0, env)                       # 4–10 d bin empty -> fallback + 25 km floor
    assert v == 25.0 and lab.endswith("+fallback")
    obj = {"norad": 1, "epoch": T0}
    env_km, src, *_ = A.envelope_for(obj, T0 + timedelta(hours=1), {1: {"grade": "TRUST", "err_km": 2.0}}, env)
    assert env_km == 5.0 and src == "measured_or_age_p90"     # max(measured 2, P90 5)


def test_envelope_stats():
    s = A.envelope_stats([{"env_sum_km": x} for x in (10.0, 20.0, 30.0, None)])
    assert s["n"] == 3 and s["p50_km"] == 20.0 and s["n_env_ge_25"] == 1
