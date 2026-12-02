import math
import pytest
from sgp4.api import Satrec, WGS72

from ost import score
from ost.common import age_bin, AGE_LABELS, timing_s, timing_signed_s, percentile


# ---------- classify(): boundaries and precedence ----------
@pytest.mark.parametrize("err,age,want", [
    (100.0, 0.1, "UNUSABLE"),      # >= 100 km
    (99.999, 0.1, "DIVERGED"),     # >= 25 km
    (25.0, 0.1, "DIVERGED"),
    (24.999, 0.1, "WATCH"),        # below 25 km, no median given -> relative rule off
])
def test_absolute_boundaries(err, age, want):
    assert score.classify(err, age, None) == want


def test_relative_rule_and_floor():
    assert score.classify(9.99, 0.1, 1.0) == "WATCH"      # below the 10 km floor
    assert score.classify(10.0, 0.1, 1.0) == "DIVERGED"   # floor reached, >= 5x median
    assert score.classify(14.0, 0.1, 3.0) == "WATCH"      # 5x3 = 15 not reached
    assert score.classify(15.0, 0.1, 3.0) == "DIVERGED"
    assert score.classify(20.0, 0.1, None) == "WATCH"     # no median -> absolute rules only


def test_trust_boundaries():
    assert score.classify(5.0, 0.5, 1.0) == "TRUST"       # TRUST is err <= 5 km (inclusive)
    assert score.classify(5.0001, 0.5, 1.0) == "WATCH"
    assert score.classify(1.0, 1.4999, 1.0) == "TRUST"
    assert score.classify(1.0, 1.5, 1.0) == "WATCH"       # age < 1.5 d (exclusive)


def test_precedence():
    assert score.classify(150.0, 5.0, 1.0) == "UNUSABLE"  # UNUSABLE beats STALE
    assert score.classify(30.0, 5.0, 1.0) == "DIVERGED"   # DIVERGED beats STALE
    assert score.classify(1.0, 2.0, 1.0) == "STALE"       # STALE beats TRUST (age >= 2 d)
    assert score.classify(1.0, 1.99, 1.0) == "WATCH"
    assert score.classify(1.0, -0.2, None) == "TRUST"     # GP newer than SupGP


def test_classify_overrides():
    assert score.classify(6.0, 0.5, 1.0, trust_km=7) == "TRUST"
    assert score.classify(20.0, 0.5, None, diverged_km=15) == "DIVERGED"


# ---------- age_bin(): boundaries ----------
@pytest.mark.parametrize("age,label", [
    (0.0, "0–3h"), (0.125, "0–3h"), (0.12501, "3–12h"), (0.5, "3–12h"), (0.50001, "12–24h"),
    (1.0, "12–24h"), (2.0, "1–2d"), (4.0, "2–4d"), (10.0, "4–10d"), (10.001, "10d+"), (500.0, "10d+"),
])
def test_age_bin(age, label):
    assert age_bin(age)[1] == label


def test_percentile():
    assert percentile([1, 2, 3, 4], 50) == 2.5
    assert percentile([7], 90) == 7
    assert percentile([], 50) is None


# ---------- ric(): orthogonality / completeness ----------
def test_ric_decomposition():
    r = [7000.0, 0.0, 0.0]; v = [0.0, 7.5, 0.1]
    for d in ([1.0, 0, 0], [0, 2.0, 0], [0, 0, 3.0], [0.3, -4.0, 2.2]):
        p = [a + b for a, b in zip(r, d)]
        err, R, A, C = score.ric(p, r, v)
        assert math.isclose(err, math.sqrt(sum(x * x for x in d)), rel_tol=1e-12)
        assert math.isclose(err * err, R * R + A * A + C * C, rel_tol=1e-9)   # orthonormal basis
    err, R, A, C = score.ric([7001.0, 0, 0], r, v)
    assert math.isclose(R, 1.0) and abs(A) < 1e-12 and abs(C) < 1e-12
    _, R, A, C = score.ric([7000.0, 1.0, 0.0], r, v)
    assert A > 0.99 and abs(R) < 1e-12                                       # along = direction of motion


def test_along_arc_matches_linear_for_small_and_is_arc_for_large():
    r = [7000.0, 0.0, 0.0]; v = [0.0, 7.5, 0.0]
    small = [7000.0 * math.cos(1e-4), 7000.0 * math.sin(1e-4), 0.0]
    assert math.isclose(score.along_arc_km(small, r, v), score.ric(small, r, v)[2], rel_tol=1e-6)
    ang = math.radians(120)
    big = [7000.0 * math.cos(ang), 7000.0 * math.sin(ang), 0.0]
    assert math.isclose(score.along_arc_km(big, r, v), 7000.0 * ang, rel_tol=1e-9)   # arc, not chord
    behind = [7000.0 * math.cos(-0.01), 7000.0 * math.sin(-0.01), 0.0]
    assert score.along_arc_km(behind, r, v) < 0


def test_timing_uses_along_track_only():
    assert timing_s(76.0, 7.6) == 10.0
    assert timing_s(-76.0, 7.6) == 10.0
    assert timing_s(7.6) == 1.0                # fallback speed


# ---------- energy_change(): first-principles motion label ----------
def _sat(no_kozai_rad_min, epoch_days=27000.0, bstar=0.0):
    s = Satrec()
    s.sgp4init(WGS72, "i", 1, epoch_days, bstar, 0.0, 0.0, 0.0001, 0.5, 0.9, 0.1, no_kozai_rad_min, 0.2)
    return s


def test_energy_change_labels():
    n = 15.3 * 2 * math.pi / 1440.0                     # rad/min
    gp = _sat(n); same = _sat(n)
    jd, fr = gp.jdsatepoch + 0.5, gp.jdsatepochF
    for s in (gp, same):
        s.sgp4(jd, fr)
    assert score.energy_change(gp, same, jd, fr, 0.5)["motion"] == "consistent"
    higher = _sat(n * (1 - 1e-4))                       # lower mean motion -> higher orbit (~0.46 km)
    out = score.energy_change(_sat(n), higher, jd, fr, 0.5)
    assert out["da_km"] > 0.3 and out["motion"] == "raised"
    lower = _sat(n * (1 + 3e-4))                        # ~1.4 km lower in half a day
    out = score.energy_change(_sat(n), lower, jd, fr, 0.5)
    assert out["motion"] == "lowered_faster_than_drag"


def test_drag_ceiling_monotone():
    assert score.drag_ceiling_km_day(400) > score.drag_ceiling_km_day(500) > score.drag_ceiling_km_day(600)
    assert math.isclose(score.drag_ceiling_km_day(500), 0.5)


def test_category_by_norad():
    assert score.category_of("ISS (ZARYA)", "x", 25544) == "station"
    assert score.category_of("STARLINK-1", "starlink", 44714) == "starlink"
    assert score.category_of("MISSION ISSUE DEMO", "visual", 12345) == "visual"   # 'ISS' substring no longer matches


def test_timing_signed_keeps_sign_and_matches_abs():
    assert timing_signed_s(76.0, 7.6) == 10.0      # public orbit ahead of operator orbit -> early
    assert timing_signed_s(-76.0, 7.6) == -10.0    # behind -> late
    assert abs(timing_signed_s(-33.3, 7.6)) == timing_s(-33.3, 7.6)
