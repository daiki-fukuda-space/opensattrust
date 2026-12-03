"""Unit tests for the SATCAT decayed-object filter. No network."""
import csv
from pathlib import Path

from ost.satcat import decayed_ids_from_csv, ensure_satcat, exclude_decayed


def _write_catalog(path, rows):
    fields = ["OBJECT_NAME", "OBJECT_ID", "NORAD_CAT_ID", "DECAY_DATE"]
    with open(path, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        # pad to the minimum row count accepted by the parser
        for i in range(1000):
            if i < len(rows):
                w.writerow(rows[i])
            else:
                w.writerow({
                    "OBJECT_NAME": f"OBJ-{i}",
                    "OBJECT_ID": f"1999-{i:03d}A",
                    "NORAD_CAT_ID": str(20000 + i),
                    "DECAY_DATE": "",
                })


def test_decayed_ids_from_csv(tmp_path):
    p = tmp_path / "satcat.csv"
    _write_catalog(p, [
        {"OBJECT_NAME": "ALIVE", "OBJECT_ID": "2020-001A", "NORAD_CAT_ID": "100", "DECAY_DATE": ""},
        {"OBJECT_NAME": "DEAD", "OBJECT_ID": "2020-002A", "NORAD_CAT_ID": "200", "DECAY_DATE": "2026-12-02"},
        {"OBJECT_NAME": "SPACES", "OBJECT_ID": "2020-003A", "NORAD_CAT_ID": "201", "DECAY_DATE": "  2026-11-30  "},
        {"OBJECT_NAME": "BADID", "OBJECT_ID": "2020-004A", "NORAD_CAT_ID": "not-a-number", "DECAY_DATE": "2026-01-01"},
    ])
    decayed, n = decayed_ids_from_csv(p)
    assert n == 1000
    assert decayed == {200, 201}


def test_exclude_decayed_keeps_others():
    gp = {100: "a", 200: "b", 300: "c"}
    kept, n = exclude_decayed(gp, {200, 999})
    assert n == 1
    assert kept == {100: "a", 300: "c"}
    # original mapping is not mutated
    assert gp[200] == "b"
    empty, n0 = exclude_decayed(gp, set())
    assert n0 == 0 and empty is gp


def test_ensure_uses_cache_without_network(tmp_path, monkeypatch):
    cache = tmp_path / "satcat.csv"
    _write_catalog(cache, [
        {"OBJECT_NAME": "DEAD", "OBJECT_ID": "2020-002A", "NORAD_CAT_ID": "555", "DECAY_DATE": "2026-12-01"},
    ])
    monkeypatch.setenv("OST_SATCAT_CACHE", str(cache))
    monkeypatch.setenv("OST_SATCAT_FETCH", "off")
    decayed, meta = ensure_satcat()
    assert 555 in decayed
    assert meta["status"] in ("ok", "stale_cache")
    assert meta["n_decayed"] >= 1


def test_ensure_unavailable_when_no_cache(tmp_path, monkeypatch):
    missing = tmp_path / "no-such-satcat.csv"
    monkeypatch.setenv("OST_SATCAT_CACHE", str(missing))
    monkeypatch.setenv("OST_SATCAT_FETCH", "off")
    decayed, meta = ensure_satcat()
    assert decayed == set()
    assert meta["status"] == "unavailable"
    assert meta["warning"]
