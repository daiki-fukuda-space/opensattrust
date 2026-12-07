"""about-me #33: signed along-track / timing values must never reach a public file."""
import base64
import csv
import json
import os
import subprocess
import sys

import pytest

from ost import public_guard as g

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SIGNED = ("timing_signed_s", "along_km", "along_arc_km", "radial_km", "cross_km", "da_km", "motion")


def _write_csv(path, cols, nrows=2):
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(cols)
        for i in range(nrows):
            w.writerow(["1"] * len(cols))


def test_allowed_trust_columns_pass(tmp_path):
    _write_csv(tmp_path / "trust_latest.csv", g.PUBLIC_TRUST_COLUMNS)
    assert g.check_paths([str(tmp_path)]) == 1


@pytest.mark.parametrize("col", SIGNED)
def test_any_signed_column_stops_the_build(tmp_path, col):
    _write_csv(tmp_path / "trust_latest.csv", list(g.PUBLIC_TRUST_COLUMNS) + [col])
    with pytest.raises(g.PublicGuardError):
        g.check_paths([str(tmp_path)])


def test_unknown_column_and_unknown_csv_stop(tmp_path):
    _write_csv(tmp_path / "trust_latest.csv", list(g.PUBLIC_TRUST_COLUMNS) + ["some_new_column"])
    with pytest.raises(g.PublicGuardError):
        g.check_paths([str(tmp_path)])
    (tmp_path / "trust_latest.csv").unlink()
    _write_csv(tmp_path / "other.csv", ["a"])
    with pytest.raises(g.PublicGuardError):
        g.check_paths([str(tmp_path)])


def test_projection_keeps_only_allowed_columns_in_order():
    fields = ["norad", "along_km", "err_km", "timing_signed_s", "timing_s", "radial_km"]
    rows = [dict(zip(fields, ["1", "2", "3", "4", "5", "6"]))]
    cols, out = g.project_csv_rows(fields, rows, "trust_latest.csv")
    assert cols == ["norad", "err_km", "timing_s"]
    assert out == [{"norad": "1", "err_km": "3", "timing_s": "5"}]
    g.check_csv_header(cols, "trust_latest.csv")


def _summary():
    return {
        "starlink": {"n": 10, "grades": {"TRUST": 5}, "p50_km": 1.0},
        "snapshots": {"gp_snapshots": [{"name": "x", "path": "raw/x.csv.gz", "fetched_utc": "2026-12-01T00:00:00+00:00"}]},
        "timing_s_definition": "unsigned",
        "timing_signed_s_definition": "signed",
        "worst20": [{"norad": 1, "name": "A", "grade": "UNUSABLE", "err_km": 9.0, "age_days": 1.0, "dtc": False,
                     "six_digit": False, "along_km": -5.0, "timing_s": 3.0, "timing_signed_s": -3.0}],
    }


def test_public_summary_drops_signed_and_paths_and_passes_the_check():
    pub = g.public_summary(_summary())
    assert "timing_signed_s_definition" not in pub
    assert set(pub["worst20"][0]) == {"norad", "name", "grade", "err_km", "age_days", "dtc", "six_digit", "timing_s"}
    assert "path" not in json.dumps(pub)
    g.check_summary(pub)


def test_summary_with_signed_worst20_is_rejected_by_the_check():
    with pytest.raises(g.PublicGuardError):
        g.check_summary(_summary())


def test_nested_signed_key_in_any_json_is_rejected(tmp_path):
    (tmp_path / "approaches_summary.json").write_text(json.dumps({"a": [{"b": {"along_arc_km": 1}}]}))
    with pytest.raises(g.PublicGuardError):
        g.check_paths([str(tmp_path)])
    (tmp_path / "approaches_summary.json").write_text(json.dumps({"a": [{"b": {"miss_km": 1}}]}))
    assert g.check_paths([str(tmp_path)]) == 1


def _core(n=3, cols=g.TF_COLS):
    tf = base64.b64encode(b"\0" * (4 * cols * n)).decode()
    return {"t_ref": "x", "files": {}, "summary": g.public_summary(_summary()), "approaches": {}, "check": {}, "fit_stats": {},
            "obj": {"name": ["a"] * n}, "flags": "", "tf": tf, "ap25": "", "ap25_n": 0, "src": [], "cat": [], "history": [],
            "built_utc": "x"}


def test_core_with_three_unsigned_columns_passes(tmp_path):
    g.check_core(_core())
    p = tmp_path / "data-core.js"
    p.write_text("window.OST_DATA=" + json.dumps(_core()) + ";\n")
    assert g.check_paths([str(p)]) == 1


def test_core_with_extra_packed_column_is_rejected():
    with pytest.raises(g.PublicGuardError):
        g.check_core(_core(cols=5))  # the old layout carried radial, along and signed timing


def test_core_with_unknown_top_level_key_is_rejected():
    c = _core(); c["extra"] = 1
    with pytest.raises(g.PublicGuardError):
        g.check_core(c)


def test_bundle_text_check(tmp_path):
    (tmp_path / "app.js").write_text("var a=1;")
    assert g.check_paths([str(tmp_path)]) == 1
    (tmp_path / "app.js").write_text("var a=x.timing_signed_s;")
    with pytest.raises(g.PublicGuardError):
        g.check_paths([str(tmp_path)])


def test_cli_exit_codes(tmp_path):
    _write_csv(tmp_path / "trust_latest.csv", g.PUBLIC_TRUST_COLUMNS)
    cmd = [sys.executable, os.path.join(HERE, "ost", "public_guard.py"), "check", str(tmp_path)]
    assert subprocess.run(cmd, capture_output=True).returncode == 0
    _write_csv(tmp_path / "trust_latest.csv", list(g.PUBLIC_TRUST_COLUMNS) + ["along_km"])
    r = subprocess.run(cmd, capture_output=True, text=True)
    assert r.returncode == 1 and "FAILED" in r.stderr


def _run_save_history(tmp_path, summary):
    d = tmp_path / "data"; d.mkdir()
    (d / "summary.json").write_text(json.dumps(summary))
    with open(d / "trust_latest.csv", "w", newline="") as f:
        w = csv.writer(f); w.writerow(["norad", "category", "err_km", "along_km"]); w.writerow([1, "starlink", 30.0, -4.0])
    h = tmp_path / "history"
    r = subprocess.run([sys.executable, os.path.join(HERE, "site", "tools", "save_history.py"), str(d), str(h)],
                       capture_output=True, text=True)
    return r, h


def test_save_history_writes_no_signed_values(tmp_path):
    r, h = _run_save_history(tmp_path, _summary())
    assert r.returncode == 0, r.stderr
    out = json.load(open(h / "2026-12-01" / "summary.json"))
    g.check_summary(out)
    raw = (h / "2026-12-01" / "summary.json").read_text()
    for w in ("timing_signed", "along_", "raw/x.csv.gz"):
        assert w not in raw
    assert out["starlink_err_ge_25_n"] == 1
    assert g.check_paths([str(h)]) == 1


def test_committed_history_passes_the_guard():
    hdir = os.path.join(HERE, "history")
    if os.path.isdir(hdir):
        g.check_paths([hdir])
