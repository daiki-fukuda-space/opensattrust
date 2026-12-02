"""Shared helpers for OpenSatTrust."""
import csv, gzip, glob, json, math, os
from datetime import datetime, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data")
REPORTS = os.path.join(ROOT, "reports")
# Raw snapshots live in data/raw/YYYY-MM-DD/<stamp>_<gp|sup>_<name>.csv.gz (written by fetch.py; never committed).
LOCAL_RAW = os.environ.get("OST_RAW", os.path.join(DATA, "raw"))
# Optional extra snapshot root (e.g. another local copy). Empty by default.
OSA_RAW = os.environ.get("OSA_RAW", "")
CONFIG = os.path.join(ROOT, "config.json")


def load_config():
    with open(CONFIG, encoding="utf-8") as f:
        return json.load(f)

# Approximate LEO speed at ~550 km altitude (circular); fallback for the timing analogy only.
LEO_KM_PER_S = 7.6
ISS_NORAD = 25544
# Warn when the GP and SupGP files were fetched this far apart (they should come from one fetch).
MAX_FETCH_SKEW_H = 3.0

# Age bins in days. Edges are inclusive on the right except the last.
AGE_EDGES = [0.0, 0.125, 0.5, 1.0, 2.0, 4.0, 10.0, 99.0]
AGE_LABELS = ["0–3h", "3–12h", "12–24h", "1–2d", "2–4d", "4–10d", "10d+"]


def utcnow():
    return datetime.now(timezone.utc)


def parse_epoch(s):
    return datetime.fromisoformat(s).replace(tzinfo=timezone.utc)


def jd_of(dt):
    from sgp4.api import jday
    sec = dt.second + dt.microsecond / 1e6
    return jday(dt.year, dt.month, dt.day, dt.hour, dt.minute, sec)


def list_snapshots(raw_roots, kind=None):
    out = []
    for root in raw_roots:
        if not root or not os.path.isdir(root):
            continue
        for p in glob.glob(os.path.join(root, "*", "*.csv.gz")):
            base = os.path.basename(p)[:-7]
            try:
                stamp, k, name = base.split("_", 2)
            except ValueError:
                continue
            fetched = datetime.strptime(stamp, "%Y%m%dT%H%M%SZ").replace(tzinfo=timezone.utc)
            if kind and k != kind:
                continue
            out.append({"path": p, "kind": k, "name": name, "fetched": fetched})
    out.sort(key=lambda d: d["fetched"])
    return out


def latest_by_name(snaps):
    """Keep the most recently fetched snapshot for each (kind, name)."""
    best = {}
    for s in snaps:
        key = (s["kind"], s["name"])
        if key not in best or s["fetched"] > best[key]["fetched"]:
            best[key] = s
    return list(best.values())


def read_snapshot(path):
    with gzip.open(path, "rt", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def percentile(sorted_vals, p):
    if not sorted_vals:
        return None
    if len(sorted_vals) == 1:
        return sorted_vals[0]
    i = (p / 100) * (len(sorted_vals) - 1)
    lo = int(math.floor(i))
    hi = int(math.ceil(i))
    if lo == hi:
        return sorted_vals[lo]
    w = i - lo
    return sorted_vals[lo] * (1 - w) + sorted_vals[hi] * w


def age_bin(age_days):
    for i, edge in enumerate(AGE_EDGES[1:]):
        if age_days <= edge:
            return i, AGE_LABELS[i]
    return len(AGE_LABELS) - 1, AGE_LABELS[-1]


def timing_s(along_km, speed_kms=None):
    """'How many seconds early/late' the public orbit puts the satellite: along-track (arc) error
    divided by the orbital speed (the satellite's own |v| when known). Radial/cross-track parts
    are not a timing error, so they are excluded. Approximation; see METHODOLOGY.md."""
    v = speed_kms if speed_kms else LEO_KM_PER_S
    return round(abs(along_km) / v, 1)


def timing_signed_s(along_km, speed_kms=None):
    """Signed version of timing_s. Positive = the public orbit puts the satellite AHEAD of the operator
    orbit along its direction of motion (so it predicts the satellite arrives EARLY); negative = behind
    (arrives LATE). Same sign as the along-track arc; |value| equals timing_s."""
    v = speed_kms if speed_kms else LEO_KM_PER_S
    return round(along_km / v, 1)


# Rough distance analogies, labelled as だいたい / roughly.
# Sources of the place-to-place km are well-known rail/road distances, rounded.
ANALOGIES = [
    (0.4, "東京駅→日本橋", "Tokyo Station → Nihonbashi"),
    (1.0, "東京駅→東京タワーの足元くらい", "about Tokyo Station → the foot of Tokyo Tower"),
    (3.0, "東京駅→上野", "Tokyo Station → Ueno"),
    (7.0, "山手線で1〜2駅ぶん", "1–2 stops on the Yamanote line"),
    (10.0, "東京駅→渋谷", "Tokyo Station → Shibuya"),
    (15.0, "東京駅→品川〜川崎", "Tokyo Station → Shinagawa / Kawasaki"),
    (25.0, "東京駅→横浜の手前", "almost Tokyo Station → Yokohama"),
    (50.0, "東京駅→千葉くらい", "about Tokyo Station → Chiba"),
    (100.0, "東京駅→熱海くらい", "about Tokyo Station → Atami"),
    (200.0, "東京駅→静岡の手前", "almost Tokyo Station → Shizuoka"),
    (300.0, "東京駅→名古屋の手前", "almost Tokyo Station → Nagoya"),
    (500.0, "東京駅→大阪の手前", "almost Tokyo Station → Osaka"),
    (1000.0, "東京〜広島くらい", "about Tokyo → Hiroshima"),
    (3000.0, "東京〜シンガポールくらい", "about Tokyo → Singapore"),
    (9000.0, "東京〜ロンドンくらい", "about Tokyo → London"),
    (10800.0, "東京〜ニューヨークくらい", "about Tokyo → New York"),
]



def analogy(err_km, lang="ja"):
    if err_km is None or err_km != err_km:
        return ""
    best = ANALOGIES[0]
    for item in ANALOGIES:
        if abs(item[0] - err_km) < abs(best[0] - err_km):
            best = item
        elif abs(item[0] - err_km) == abs(best[0] - err_km) and item[0] >= err_km:
            best = item
    # Prefer the first analogy that is >= err, if close; else nearest.
    for item in ANALOGIES:
        if item[0] >= err_km and item[0] / max(err_km, 1e-6) <= 1.6:
            best = item
            break
    return best[1] if lang == "ja" else best[2]


def write_json(path, obj):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)
