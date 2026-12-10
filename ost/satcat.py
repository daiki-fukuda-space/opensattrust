"""CelesTrak SATCAT helper: drop objects that already have a DECAY_DATE.

Source: https://celestrak.org/pub/satcat.csv (CelesTrak, Dr. T.S. Kelso).
Fetched at most once per local day and cached under data/cache/. A fetch
failure is a warning only — scoring continues with a recent cache, or
without the filter if no cache is available.
"""
import csv, gzip, json, os, sys, time, http.client, urllib.error, urllib.request
from datetime import datetime, timezone

try:
    from .common import DATA, load_config, utcnow
except ImportError:
    from common import DATA, load_config, utcnow

SATCAT_URL = "https://celestrak.org/pub/satcat.csv"
CACHE_DIR = os.path.join(DATA, "cache")
CACHE_CSV = os.path.join(CACHE_DIR, "satcat.csv")
CACHE_META = os.path.join(CACHE_DIR, "satcat.meta.json")
STALE_MAX_DAYS = 7
DEFAULT_UA = "OpenSatTrust/1.0 (non-commercial research; one fetch per day)"


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


_OPENER = urllib.request.build_opener(_NoRedirect)


def _user_agent():
    ua = os.environ.get("OST_USER_AGENT")
    if ua:
        return ua
    try:
        return load_config()["user_agent"]
    except Exception:
        return DEFAULT_UA


def _meta_template():
    return {
        "status": "unavailable",  # ok | stale_cache | unavailable
        "source_url": SATCAT_URL,
        "cache_path": CACHE_CSV,
        "fetched_utc": None,
        "n_rows": 0,
        "n_decayed": 0,
        "warning": None,
    }


def _read_meta(path=CACHE_META):
    if not os.path.isfile(path):
        return {}
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, json.JSONDecodeError):
        return {}


def _write_meta(meta, path=CACHE_META):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False, indent=2)
        f.write("\n")
    os.replace(tmp, path)


def _local_date(dt):
    return dt.astimezone().date()


def cache_is_from_today(csv_path=CACHE_CSV, meta=None, now=None):
    now = now or utcnow()
    meta = meta if meta is not None else _read_meta()
    fetched = meta.get("fetched_utc")
    if fetched:
        try:
            dt = datetime.fromisoformat(fetched)
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            return _local_date(dt) == _local_date(now)
        except ValueError:
            pass
    if os.path.isfile(csv_path) and os.path.getsize(csv_path) > 0:
        mtime = datetime.fromtimestamp(os.path.getmtime(csv_path), tz=timezone.utc)
        return _local_date(mtime) == _local_date(now)
    return False


def cache_age_days(csv_path=CACHE_CSV, meta=None, now=None):
    now = now or utcnow()
    meta = meta if meta is not None else _read_meta()
    fetched = meta.get("fetched_utc")
    dt = None
    if fetched:
        try:
            dt = datetime.fromisoformat(fetched)
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
        except ValueError:
            dt = None
    if dt is None and os.path.isfile(csv_path):
        dt = datetime.fromtimestamp(os.path.getmtime(csv_path), tz=timezone.utc)
    if dt is None:
        return None
    return (now - dt).total_seconds() / 86400.0


def decayed_ids_from_csv(path):
    """Return (set of int NORAD ids with a non-empty DECAY_DATE, n_rows)."""
    decayed = set()
    n = 0
    with open(path, encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        if not reader.fieldnames or "NORAD_CAT_ID" not in reader.fieldnames or "DECAY_DATE" not in reader.fieldnames:
            raise ValueError("SATCAT CSV missing NORAD_CAT_ID or DECAY_DATE")
        for row in reader:
            n += 1
            if not (row.get("DECAY_DATE") or "").strip():
                continue
            try:
                decayed.add(int(str(row["NORAD_CAT_ID"]).strip()))
            except (TypeError, ValueError, KeyError):
                continue
    if n < 1000:
        raise ValueError(f"SATCAT CSV too small ({n} rows)")
    return decayed, n


def exclude_decayed(mapping, decayed):
    """Return (kept mapping, n_removed) for a NORAD-keyed dict."""
    if not decayed or not mapping:
        return mapping, 0
    kept = {k: v for k, v in mapping.items() if k not in decayed}
    return kept, len(mapping) - len(kept)


# One rule for every box -> CelesTrak fetch (about-me #37, approved 2026-12-08):
#   * HTTP errors (4xx/5xx) and redirects (3xx, never followed) are never retried;
#   * a network error, or an incomplete / broken body, gets exactly ONE retry after RETRY_PAUSE_S;
#   * a second failure in a row stops.
RETRY_PAUSE_S = 60


def _download_once(url, dest, ua, timeout=60):
    """One attempt. Write dest atomically. Raises on any non-200, redirect or bad body."""
    req = urllib.request.Request(url, headers={"User-Agent": ua, "Accept-Encoding": "gzip"})
    try:
        with _OPENER.open(req, timeout=timeout) as r:
            if r.status != 200:
                raise RuntimeError(f"HTTP {r.status} for {url}")
            body = r.read()
            if r.headers.get("Content-Encoding", "").lower() == "gzip":
                body = gzip.decompress(body)
    except urllib.error.HTTPError as e:  # 3xx (not followed), 4xx, 5xx
        raise RuntimeError(f"HTTP {e.code} for {url}") from None
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        raise RuntimeError(f"network error for {url}: {e}") from None
    text = body.decode("utf-8")
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    tmp = dest + ".part"
    with open(tmp, "w", encoding="utf-8", newline="") as f:
        f.write(text)
    # Validate before replacing the previous cache.
    decayed, n = decayed_ids_from_csv(tmp)
    os.replace(tmp, dest)
    return decayed, n


def _tried_today(meta, now):
    """True if meta records a SATCAT fetch attempt on the same local day as now."""
    tried = meta.get("last_attempt_utc")
    if not tried:
        return False
    try:
        dt = datetime.fromisoformat(tried)
    except (TypeError, ValueError):
        return False
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return _local_date(dt) == _local_date(now)


def _download(url, dest, ua, timeout=60, sleep=time.sleep, retry_pause=None):
    """Download with the one rule above.

    HTTP errors / redirects: no retry. Network error or broken body (SATCAT not readable):
    one retry after retry_pause seconds (default 60). A second failure raises.
    """
    if retry_pause is None:
        retry_pause = RETRY_PAUSE_S
    attempts = 0
    while True:
        attempts += 1
        try:
            return _download_once(url, dest, ua, timeout)
        except Exception as e:  # noqa: BLE001
            is_http = str(e).startswith("HTTP ")
            retryable = isinstance(e, (RuntimeError, ValueError, UnicodeDecodeError,
                                       http.client.HTTPException, OSError))
            if not is_http and retryable and attempts < 2:
                sleep(retry_pause)
                continue
            raise


def ensure_satcat(fetch=None, cache_path=None, url=None):
    """Load decayed NORAD ids, fetching SATCAT at most once per local day.

    Returns (decayed_ids: set[int], meta: dict). Never raises for network
    errors: on failure, a cache up to STALE_MAX_DAYS old is reused, otherwise
    an empty set is returned and meta['status'] is 'unavailable'.

    At most one fetch attempt per local day (about-me #42): the attempt is
    recorded in the meta file before it starts, so a later caller on the
    same day (fetch.py -> score.py -> approaches.py) only reads the cache,
    also after a failed attempt.
    """
    cache_path = cache_path or os.environ.get("OST_SATCAT_CACHE") or CACHE_CSV
    meta_path = cache_path + ".meta.json" if cache_path != CACHE_CSV else CACHE_META
    url = url or SATCAT_URL
    if fetch is None:
        fetch = os.environ.get("OST_SATCAT_FETCH", "on").lower() not in ("0", "off", "false", "no")

    meta = _meta_template()
    meta["source_url"] = url
    meta["cache_path"] = cache_path
    stored = _read_meta(meta_path)
    now = utcnow()

    def _load_existing(status, warning=None):
        try:
            decayed, n = decayed_ids_from_csv(cache_path)
        except (OSError, ValueError) as e:
            out = _meta_template()
            out["source_url"] = url
            out["cache_path"] = cache_path
            out["status"] = "unavailable"
            out["warning"] = f"SATCAT cache unreadable: {e}"
            return set(), out
        out = dict(stored) if stored else _meta_template()
        out["status"] = status
        out["source_url"] = url
        out["cache_path"] = cache_path
        out["n_rows"] = n
        out["n_decayed"] = len(decayed)
        out["warning"] = warning
        if not out.get("fetched_utc"):
            out["fetched_utc"] = datetime.fromtimestamp(
                os.path.getmtime(cache_path), tz=timezone.utc
            ).isoformat(timespec="seconds")
        return decayed, out

    if os.path.isfile(cache_path) and os.path.getsize(cache_path) > 0 and cache_is_from_today(cache_path, stored, now):
        decayed, out = _load_existing("ok")
        if out["status"] == "ok":
            _write_meta(out, meta_path)
            return decayed, out

    disabled_reason = "SATCAT fetch disabled"
    if fetch and _tried_today(stored, now):
        fetch = False
        disabled_reason = "SATCAT already tried today (at most once per day)"
    if fetch:
        # Record the attempt before it starts; if that cannot be recorded, do not fetch.
        mark = dict(stored) if stored else _meta_template()
        mark["last_attempt_utc"] = now.isoformat(timespec="seconds")
        try:
            _write_meta(mark, meta_path)
            stored = mark
        except OSError as e:
            fetch = False
            disabled_reason = f"SATCAT attempt could not be recorded ({e}); not fetching"
    if fetch:
        try:
            decayed, n = _download(url, cache_path, _user_agent())
            out = _meta_template()
            out["status"] = "ok"
            out["source_url"] = url
            out["cache_path"] = cache_path
            out["fetched_utc"] = now.isoformat(timespec="seconds")
            out["last_attempt_utc"] = mark["last_attempt_utc"]
            out["n_rows"] = n
            out["n_decayed"] = len(decayed)
            _write_meta(out, meta_path)
            print(f"SATCAT fetched: {n} rows, {len(decayed)} with DECAY_DATE")
            return decayed, out
        except Exception as e:
            warn = f"SATCAT fetch failed ({e}); "
            age = cache_age_days(cache_path, stored, now)
            if os.path.isfile(cache_path) and age is not None and age <= STALE_MAX_DAYS:
                warn += f"reusing cache {age:.1f} d old"
                print(f"WARNING: {warn}", file=sys.stderr)
                decayed, out = _load_existing("stale_cache", warn)
                _write_meta(out, meta_path)
                return decayed, out
            warn += "no usable cache; comparison will not filter decayed objects"
            print(f"WARNING: {warn}", file=sys.stderr)
            out = _meta_template()
            out["source_url"] = url
            out["cache_path"] = cache_path
            out["warning"] = warn
            return set(), out

    # fetch disabled, or already tried today
    age = cache_age_days(cache_path, stored, now)
    if os.path.isfile(cache_path) and os.path.getsize(cache_path) > 0:
        if age is not None and age <= STALE_MAX_DAYS:
            status = "ok" if cache_is_from_today(cache_path, stored, now) else "stale_cache"
            warning = None if status == "ok" else (
                f"{disabled_reason}; reusing cache {age:.1f} d old"
            )
            if warning:
                print(f"WARNING: {warning}", file=sys.stderr)
            decayed, out = _load_existing(status, warning)
            return decayed, out
    out = _meta_template()
    out["source_url"] = url
    out["cache_path"] = cache_path
    out["warning"] = f"{disabled_reason} and no usable cache; comparison will not filter decayed objects"
    print(f"WARNING: {out['warning']}", file=sys.stderr)
    return set(), out
