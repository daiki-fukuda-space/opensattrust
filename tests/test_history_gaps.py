import importlib.util, json, os

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _load_build_data(monkeypatch, hdir):
    monkeypatch.setenv("OST_HISTORY", str(hdir))
    spec = importlib.util.spec_from_file_location("build_data_under_test", os.path.join(HERE, "site", "build_data.py"))
    mod = importlib.util.module_from_spec(spec)
    src = open(os.path.join(HERE, "site", "build_data.py"), encoding="utf-8").read()
    # only the history function is needed; exec up to the first top-level use of real data
    ns = {"__file__": os.path.join(HERE, "site", "build_data.py")}
    head = src[: src.index("def history_rows():")]
    body = src[src.index("def history_rows():"):]
    body = body[: body.index("\n    return rows\n") + len("\n    return rows\n")]
    exec(compile("import os, json\nROOT = %r\n" % HERE + body, "build_data_history", "exec"), ns)
    return ns["history_rows"]


def _summary(n=100, trust=60):
    return {"starlink": {"n": n, "grades": {"TRUST": trust, "DIVERGED": 5}, "p50_km": 3.0, "p90_km": 20.0},
            "snapshots": {"gp_snapshots": [{"fetched_utc": "2026-12-01T01:28:13+00:00"}]}}


def test_missing_days_are_explicit_and_not_interpolated(tmp_path, monkeypatch):
    for d in ("2026-12-01", "2026-12-04"):
        (tmp_path / d).mkdir()
        (tmp_path / d / "summary.json").write_text(json.dumps(_summary()))
    (tmp_path / "2026-12-03").mkdir()
    (tmp_path / "2026-12-03" / "missing.json").write_text(json.dumps({"reason": "box offline"}))
    rows = _load_build_data(monkeypatch, tmp_path)()
    assert [r["date"] for r in rows] == ["2026-12-01", "2026-12-02", "2026-12-03", "2026-12-04"]
    assert [r["missing"] for r in rows] == [False, True, True, False]
    assert rows[2]["reason"] == "box offline"
    for r in rows:
        if r["missing"]:
            assert "trust_pct" not in r                  # no interpolated numbers


def test_no_history(tmp_path, monkeypatch):
    assert _load_build_data(monkeypatch, tmp_path / "nope")() == []


def test_save_history_first_write_wins(tmp_path):
    import subprocess, sys
    data = tmp_path / "data"; hist = tmp_path / "history"; data.mkdir()
    s = _summary(); s["snapshots"]["gp_snapshots"][0]["fetched_utc"] = "2026-12-05T01:28:13+00:00"
    (data / "summary.json").write_text(json.dumps(s))
    (data / "trust_latest.csv").write_text("category,err_km\nstarlink,3.0\n")
    tool = os.path.join(HERE, "site", "tools", "save_history.py")
    subprocess.run([sys.executable, tool, str(data), str(hist)], check=True, capture_output=True)
    first = (hist / "2026-12-05" / "summary.json").read_text()
    s["starlink"]["n"] = 999
    (data / "summary.json").write_text(json.dumps(s))
    out = subprocess.run([sys.executable, tool, str(data), str(hist)], check=True, capture_output=True, text=True)
    assert "kept as recorded" in out.stdout
    assert (hist / "2026-12-05" / "summary.json").read_text() == first
