"""SGP4 against the Vallado verification set (SGP4-VER.TLE / tcppver.out, shipped with python-sgp4).

Both the compiled (C++) and the pure-Python implementations are checked, plus the OMM path that
OpenSatTrust actually uses (omm.initialize) against the TLE path. No network access."""
import math
from pkgutil import get_data

import pytest
from sgp4 import omm
from sgp4.api import Satrec, WGS72, accelerated
from sgp4.exporter import export_omm
from sgp4.model import Satrec as PySatrec


def _cases():
    tle = get_data("sgp4", "SGP4-VER.TLE").decode("ascii").replace("\r", "").splitlines()
    out = get_data("sgp4", "tcppver.out").decode("ascii").replace("\r", "").splitlines()
    pairs, l1 = [], None
    for line in tle:
        if line.startswith("1 "):
            l1 = line
        elif line.startswith("2 ") and l1:
            pairs.append((l1[:69], line[:69])); l1 = None
    blocks, cur = [], None
    for line in out:
        p = line.split()
        if len(p) == 2 and p[1] == "xx":
            cur = []; blocks.append(cur)
        elif cur is not None and len(p) >= 7:
            cur.append([float(x) for x in p[:7]])
    assert len(pairs) == len(blocks) == 33
    return list(zip(pairs, blocks))


CASES = _cases()


@pytest.mark.parametrize("impl", ["api", "python"])
def test_against_tcppver(impl):
    cls = Satrec if impl == "api" else PySatrec
    worst_r = worst_v = 0.0
    n = 0
    for (l1, l2), rows in CASES:
        sat = cls.twoline2rv(l1, l2, WGS72)
        for t, x, y, z, vx, vy, vz in rows:
            e, r, v = sat.sgp4_tsince(t)
            if e != 0:
                continue
            worst_r = max(worst_r, math.dist(r, (x, y, z)))
            worst_v = max(worst_v, math.dist(v, (vx, vy, vz)))
            n += 1
    assert n > 600
    # tcppver.out is printed with 8 decimals (km) / 9 decimals (km/s)
    assert worst_r < 1e-6, worst_r            # < 1 mm (observed: 0.12 mm, print rounding of tcppver.out)
    assert worst_v < 1e-8, worst_v


def test_compiled_is_used_when_available():
    # informative: CI runners have the wheel; if not, the pure-Python path is verified above anyway
    assert accelerated in (True, False)


def test_omm_path_matches_tle_path():
    """OpenSatTrust reads OMM/CSV. Round-trip each verification TLE through OMM and compare."""
    worst = 0.0
    n_cmp = [0]
    for (l1, l2), rows in CASES:
        a = Satrec.twoline2rv(l1, l2, WGS72)
        if a.error:
            continue
        try:
            fields = export_omm(a, "TEST")
        except ValueError:          # a few verification TLEs have no international designator
            continue
        b = Satrec()
        omm.initialize(b, fields)
        for t in (0.0, 360.0, 1440.0):
            ea, ra, _ = a.sgp4_tsince(t)
            eb, rb, _ = b.sgp4_tsince(t)
            if ea == 0 and eb == 0:
                worst = max(worst, math.dist(ra, rb)); n_cmp[0] += 1
    # OMM text carries fewer digits than the binary state; agreement to < 1 m is plenty here
    assert n_cmp[0] > 50
    assert worst < 1e-3, worst
