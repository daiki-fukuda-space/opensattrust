"""Fetch today's public CelesTrak GP + Supplemental GP files — politely.

Data source: CelesTrak (https://celestrak.org), Dr. T.S. Kelso. Please credit CelesTrak.
Endpoints used (documented on celestrak.org):
  GP     https://celestrak.org/NORAD/elements/gp.php?GROUP=<group>&FORMAT=csv
  SupGP  https://celestrak.org/NORAD/elements/supplemental/sup-gp.php?FILE=<file>&FORMAT=csv

Etiquette, following https://celestrak.org/usage-policy.php :
  * at most one download per file per day (skip if fetched < min_hours_between_fetches ago);
  * compressed transfer (Accept-Encoding: gzip) and the compact CSV format;
  * an identifying User-Agent with the project URL;
  * a pause between requests;
  * one rule for every box -> CelesTrak fetch (about-me #37): HTTP errors (4xx/5xx) and redirects
    (3xx, never followed) stop immediately and are never retried; a network error or an incomplete /
    broken body gets exactly one retry after 60 s; a second failure in a row stops. This module makes
    one attempt per call (the control-group caller adds the one retry) and exits non-zero so a human
    looks at it. Files already saved this run are kept. See DATA_NOTICE.md for the daily counts.
  * SATCAT (https://celestrak.org/pub/satcat.csv) is also fetched at most once per day
    and cached; a SATCAT failure is a warning only and does not stop the run.
"""
import csv, gzip, io, os, sys, time, http.client, urllib.error, urllib.request
from datetime import timedelta

try:  # package style (python -m ost.fetch) or plain script
    from .common import LOCAL_RAW, load_config, list_snapshots, utcnow
    from .satcat import ensure_satcat
except ImportError:
    from common import LOCAL_RAW, load_config, list_snapshots, utcnow
    from satcat import ensure_satcat

GP_URL = "https://celestrak.org/NORAD/elements/gp.php?GROUP={g}&FORMAT=csv"
SUP_URL = "https://celestrak.org/NORAD/elements/supplemental/sup-gp.php?FILE={f}&FORMAT=csv"
PAUSE_S = 5


class StopFetching(Exception):
    pass


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """Treat any redirect (e.g. 301) as a stop signal instead of silently following it."""
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


_OPENER = urllib.request.build_opener(_NoRedirect)


def get(url, ua):
    req = urllib.request.Request(url, headers={"User-Agent": ua, "Accept-Encoding": "gzip"})
    try:
        with _OPENER.open(req, timeout=180) as r:
            if r.status != 200:
                raise StopFetching(f"HTTP {r.status} for {url}")
            body = r.read()
            if r.headers.get("Content-Encoding", "").lower() == "gzip":
                body = gzip.decompress(body)
            return body.decode("utf-8")
    except urllib.error.HTTPError as e:  # includes 3xx that were not followed, 4xx, 5xx
        raise StopFetching(f"HTTP {e.code} for {url} — stopping all requests (see CelesTrak usage policy)") from None
    except (urllib.error.URLError, http.client.HTTPException, TimeoutError, OSError) as e:
        # http.client.HTTPException covers IncompleteRead (a cut-off body), which is not an OSError.
        raise StopFetching(f"network error for {url}: {e} — stopping") from None


def validate(text):
    rows = list(csv.DictReader(io.StringIO(text)))
    if not rows or "NORAD_CAT_ID" not in rows[0] or "EPOCH" not in rows[0]:
        raise StopFetching("unexpected response body (no OMM CSV rows) — stopping")
    return len(rows)


def main():
    cfg = load_config()
    ua = os.environ.get("OST_USER_AGENT") or cfg["user_agent"]
    min_h = float(cfg.get("min_hours_between_fetches", 20))
    now = utcnow()
    recent = {(s["kind"], s["name"]): s["fetched"] for s in list_snapshots([LOCAL_RAW])}
    day_dir = os.path.join(LOCAL_RAW, now.strftime("%Y-%m-%d"))
    os.makedirs(day_dir, exist_ok=True)
    stamp = now.strftime("%Y%m%dT%H%M%SZ")
    jobs = [("gp", g, GP_URL.format(g=g)) for g in cfg["gp_groups"]]
    jobs += [("sup", f, SUP_URL.format(f=f)) for f in cfg["supgp_files"]]
    saved = 0
    for kind, name, url in jobs:
        last = recent.get((kind, name))
        if last and now - last < timedelta(hours=min_h):
            print(f"skip {kind}/{name}: already fetched {last:%Y-%m-%d %H:%M}Z")
            continue
        if saved:
            time.sleep(PAUSE_S)
        try:
            text = get(url, ua)
            n = validate(text)
        except StopFetching as e:
            print(f"STOP: {e}", file=sys.stderr)
            print(f"saved {saved} file(s) before stopping. Not retrying.", file=sys.stderr)
            return 2
        path = os.path.join(day_dir, f"{stamp}_{kind}_{name}.csv.gz")
        with gzip.open(path, "wt", encoding="utf-8") as f:
            f.write(text)
        print(f"saved {kind}/{name}: {n} element sets")
        saved += 1
    print(f"fetch done: {saved} saved")
    # SATCAT (decayed-object filter): at most once per local day. Failure is a
    # warning only; scoring still runs.
    _, satcat_meta = ensure_satcat()
    if satcat_meta.get("status") != "ok":
        print(f"WARNING: SATCAT not refreshed ({satcat_meta.get('status')}: {satcat_meta.get('warning')})",
              file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
