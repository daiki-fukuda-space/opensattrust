"""Save today's summaries into history/<fetch-date-UTC>/ (local paths stripped) so the site can show a daily record.
Usage: python3 tools/save_history.py [DATA_DIR] [HISTORY_DIR]"""
import csv, json, os, sys

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
from ost import public_guard  # noqa: E402  (about-me #33: no signed values in public records)

D = sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, "data")
H = sys.argv[2] if len(sys.argv) > 2 else os.path.join(ROOT, "history")


def public_summary_checked(o):
    """Local paths and signed fields removed; stops (nothing written) if anything signed is left."""
    o = public_guard.public_summary(o)
    public_guard.check_summary(o, "history")
    return o


s = json.load(open(os.path.join(D, "summary.json"), encoding="utf-8"))
day = s["snapshots"]["gp_snapshots"][0]["fetched_utc"][:10]
out = os.path.join(H, day)
# A recorded day is never silently rewritten by a later re-run of the same snapshot (first write wins).
# Set OST_HISTORY_OVERWRITE=1 to replace it deliberately (e.g. after a documented method fix).
if os.path.exists(os.path.join(out, "summary.json")) and os.environ.get("OST_HISTORY_OVERWRITE") != "1":
    print("history exists, kept as recorded:", out)
    sys.exit(0)
st = [r for r in csv.DictReader(open(os.path.join(D, "trust_latest.csv"), encoding="utf-8")) if r["category"] == "starlink"]
ge25 = sum(float(r["err_km"]) >= 25 for r in st)
s["starlink_err_ge_25_n"] = ge25
s["starlink_err_ge_25_pct"] = round(100 * ge25 / len(st), 2) if st else None
s_pub = public_summary_checked(s)  # checked BEFORE anything is written
os.makedirs(out, exist_ok=True)
json.dump(s_pub, open(os.path.join(out, "summary.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
ap = os.path.join(D, "approaches_summary.json")
if os.path.exists(ap):
    a = json.load(open(ap, encoding="utf-8"))
    a_pub = public_summary_checked(a)
    # only keep the approaches summary if it belongs to the same snapshot
    if any(x.get("fetched_utc", "")[:10] == day for x in a.get("snapshots", {}).get("gp_snapshots", [])):
        json.dump(a_pub, open(os.path.join(out, "approaches_summary.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print("history saved:", out)
