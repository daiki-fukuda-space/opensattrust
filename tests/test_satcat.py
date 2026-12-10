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


# --- At most one SATCAT fetch attempt per local day (about-me #42) ---------
# No network: _download (or, where present, the single attempt _download_once
# inside it) is replaced; real sockets are blocked.
import socket
from datetime import datetime, timedelta, timezone

import pytest

import ost.satcat as satcat

DAY1 = datetime(2026, 12, 10, 3, 0, tzinfo=timezone.utc)


@pytest.fixture(autouse=True)
def _no_network(monkeypatch):
    def blocked(*a, **k):
        raise AssertionError("network access attempted in an offline test")
    monkeypatch.setattr(socket.socket, "connect", blocked)
    monkeypatch.setattr(socket, "create_connection", blocked)


def _setup(tmp_path, monkeypatch, cache_days_old=None):
    """Cache path in tmp; fetch on (as in daily.yml and run_once.sh)."""
    cache = tmp_path / "satcat.csv"
    monkeypatch.setenv("OST_SATCAT_CACHE", str(cache))
    monkeypatch.delenv("OST_SATCAT_FETCH", raising=False)
    monkeypatch.setattr(satcat, "_user_agent", lambda: "test")
    if cache_days_old is not None:
        _write_catalog(cache, [
            {"OBJECT_NAME": "DEAD", "OBJECT_ID": "2020-002A", "NORAD_CAT_ID": "555", "DECAY_DATE": "2026-12-01"},
        ])
        fetched = DAY1 - timedelta(days=cache_days_old)
        satcat._write_meta({"status": "ok", "fetched_utc": fetched.isoformat(timespec="seconds")},
                           str(cache) + ".meta.json")
    return cache


def _at(monkeypatch, now):
    monkeypatch.setattr(satcat, "utcnow", lambda: now)


def _three_calls():
    """The three callers in one daily run: fetch, score, approaches."""
    return [ensure_satcat() for _ in range(3)]


def _stub_download(monkeypatch, error=None):
    calls = []

    def fake(url, dest, ua, *a, **k):
        calls.append(url)
        if error:
            raise RuntimeError(error)
        _write_catalog(dest, [
            {"OBJECT_NAME": "DEAD", "OBJECT_ID": "2020-002A", "NORAD_CAT_ID": "777", "DECAY_DATE": "2026-12-09"},
        ])
        return satcat.decayed_ids_from_csv(dest)
    monkeypatch.setattr(satcat, "_download", fake)
    return calls


def test_success_day_fetches_once(tmp_path, monkeypatch):
    _setup(tmp_path, monkeypatch, cache_days_old=1)
    _at(monkeypatch, DAY1)
    calls = _stub_download(monkeypatch)
    results = _three_calls()
    assert len(calls) == 1
    assert [m["status"] for _, m in results] == ["ok", "ok", "ok"]
    assert all(777 in d for d, _ in results)


@pytest.mark.parametrize("cache_days_old,expected", [(2, "stale_cache"), (None, "unavailable")])
def test_http_error_day_no_second_attempt(tmp_path, monkeypatch, cache_days_old, expected):
    _setup(tmp_path, monkeypatch, cache_days_old=cache_days_old)
    _at(monkeypatch, DAY1)
    calls = _stub_download(monkeypatch, error="HTTP 503 for SATCAT-URL")
    results = _three_calls()
    assert len(calls) == 1
    assert [m["status"] for _, m in results] == [expected] * 3


@pytest.mark.parametrize("cache_days_old,expected", [(2, "stale_cache"), (None, "unavailable")])
def test_network_error_twice_day_no_further_attempt(tmp_path, monkeypatch, cache_days_old, expected):
    """A day whose fetch failed with a network error on both tries.

    With the in-run retry of _download (a273eea, one retry after 60 s), the
    single attempts are counted: exactly 2 that day, from the first caller only.
    Without it, _download itself is counted: exactly 1.
    """
    _setup(tmp_path, monkeypatch, cache_days_old=cache_days_old)
    _at(monkeypatch, DAY1)
    if hasattr(satcat, "_download_once"):
        attempts = []

        def once(url, dest, ua, *a, **k):
            attempts.append(url)
            raise RuntimeError(f"network error for {url}: timed out")
        monkeypatch.setattr(satcat, "_download_once", once)
        monkeypatch.setattr(satcat, "RETRY_PAUSE_S", 0)
        expected_attempts = 2
    else:
        attempts = _stub_download(monkeypatch, error="network error for SATCAT-URL: timed out")
        expected_attempts = 1
    results = _three_calls()
    assert len(attempts) == expected_attempts
    assert [m["status"] for _, m in results] == [expected] * 3


def test_next_day_fetches_again(tmp_path, monkeypatch):
    _setup(tmp_path, monkeypatch, cache_days_old=2)
    _at(monkeypatch, DAY1)
    calls = _stub_download(monkeypatch, error="HTTP 503 for SATCAT-URL")
    _three_calls()
    assert len(calls) == 1
    _at(monkeypatch, DAY1 + timedelta(days=1))
    calls_ok = _stub_download(monkeypatch)
    results = _three_calls()
    assert len(calls_ok) == 1
    assert [m["status"] for _, m in results] == ["ok", "ok", "ok"]
    _at(monkeypatch, DAY1 + timedelta(days=2))
    calls_day3 = _stub_download(monkeypatch)
    _three_calls()
    assert len(calls_day3) == 1


def test_fetch_off_never_downloads(tmp_path, monkeypatch):
    _setup(tmp_path, monkeypatch, cache_days_old=2)
    _at(monkeypatch, DAY1)
    monkeypatch.setenv("OST_SATCAT_FETCH", "off")
    calls = _stub_download(monkeypatch)
    _, meta = ensure_satcat()
    assert calls == []
    assert meta["status"] == "stale_cache"
    assert meta["warning"].startswith("SATCAT fetch disabled; ")


# --- One retry rule for a single download (about-me #37) -------------------
# HTTP 4xx/5xx and redirects are never retried; a network error or a broken body
# gets exactly one retry after 60 s; a second failure raises. No network: the
# opener is replaced and sleep is recorded.
import urllib.error


class _Opener:
    def __init__(self, outcomes):
        self.outcomes = list(outcomes)
        self.calls = 0

    def open(self, req, timeout=60):
        self.calls += 1
        out = self.outcomes.pop(0)
        if isinstance(out, Exception):
            raise out
        return out


class _Resp:
    status = 200
    headers = {}

    def __init__(self, body):
        self._body = body

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def read(self):
        return self._body


_GOOD = ("OBJECT_NAME,OBJECT_ID,NORAD_CAT_ID,DECAY_DATE\n"
         + "".join(f"OBJ-{i},1999-{i:03d}A,{20000 + i},\n" for i in range(1000))).encode()


def _run_download(monkeypatch, tmp_path, outcomes):
    opener = _Opener(outcomes)
    monkeypatch.setattr(satcat, "_OPENER", opener)
    sleeps = []
    err = None
    try:
        satcat._download("https://example.invalid/satcat.csv", str(tmp_path / "s.csv"), "ua", sleep=sleeps.append)
    except Exception as e:  # noqa: BLE001
        err = e
    return opener.calls, sleeps, err


def test_download_http_error_not_retried(monkeypatch, tmp_path):
    http503 = urllib.error.HTTPError("https://example.invalid/satcat.csv", 503, "x", {}, None)
    calls, sleeps, err = _run_download(monkeypatch, tmp_path, [http503, _Resp(_GOOD)])
    assert calls == 1 and sleeps == [] and err is not None


def test_download_redirect_not_retried(monkeypatch, tmp_path):
    http302 = urllib.error.HTTPError("https://example.invalid/satcat.csv", 302, "x", {}, None)
    calls, sleeps, err = _run_download(monkeypatch, tmp_path, [http302, _Resp(_GOOD)])
    assert calls == 1 and sleeps == [] and err is not None


def test_download_network_error_one_retry_after_60s(monkeypatch, tmp_path):
    calls, sleeps, err = _run_download(
        monkeypatch, tmp_path, [urllib.error.URLError("down"), _Resp(_GOOD)])
    assert calls == 2 and sleeps == [60] and err is None


def test_download_two_network_errors_stop(monkeypatch, tmp_path):
    calls, sleeps, err = _run_download(
        monkeypatch, tmp_path, [urllib.error.URLError("a"), urllib.error.URLError("b"), _Resp(_GOOD)])
    assert calls == 2 and sleeps == [60] and err is not None
