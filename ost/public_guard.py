"""Public-output guard (about-me #33).

Nothing signed about WHICH WAY the public orbit is off (ahead/behind, early/late: the sign of tau,
the along-track component, the along-track arc, or any value that stands in for them) may reach a
public file before the pre-registered primary analysis (preregistration v1.3 section 2; 2027-03-04).

The check is an ALLOW-LIST on the final public files (site CSV/JSON/JS and history summaries):
a column or key that is not listed here stops the build. The private record
(opensattrust-history) keeps the signed values; scoring and collection are not touched.

Unlocking is NOT automatic and NOT date-based. After 2027-03-04, edit the lists below in a commit
that records the owner's approval.

CLI (exit code 1 on any violation, nothing is written):
    python ost/public_guard.py check PATH [PATH ...]      # files or directories
"""
import base64
import csv
import json
import os
import re
import sys

# Per-object columns that may appear in a public trust_latest.csv.
# Withheld: radial_km, along_km, cross_km, along_arc_km, da_km, motion, timing_signed_s
# (signed components, or values whose sign stands in for the along-track direction).
PUBLIC_TRUST_COLUMNS = (
    "norad", "name", "category", "six_digit", "dtc",
    "gp_epoch_utc", "sup_epoch_utc", "age_days", "age_bin",
    "err_km", "timing_s", "sup_rms_km", "ref_poor_fit", "grade",
    "truth_source", "data_source",
)

PUBLIC_APPROACH_COLUMNS = (
    "tca_utc", "miss_km", "rel_speed_kms", "label", "env_sum_km",
    "star_norad", "star_name", "star_grade", "star_err_km", "star_env_km", "star_env_source",
    "star_dtc", "star_six_digit",
    "other_norad", "other_name", "other_category", "other_grade", "other_err_km", "other_env_km",
    "other_env_source", "star_age_days_at_tca", "other_age_days_at_tca", "env_width_estimated",
)

# Keys of one worst20 entry in a public summary.json.
PUBLIC_WORST20_KEYS = ("norad", "name", "grade", "err_km", "age_days", "dtc", "six_digit", "timing_s")

CSV_ALLOW = {"trust_latest.csv": PUBLIC_TRUST_COLUMNS, "approaches_latest.csv": PUBLIC_APPROACH_COLUMNS}

# Top-level keys of assets/data-core.js (window.OST_DATA).
CORE_KEYS = ("t_ref", "files", "summary", "approaches", "check", "fit_stats", "obj", "flags", "tf",
             "ap25", "ap25_n", "src", "cat", "history", "built_utc")
TF_COLS = 3  # err_km, age_days, timing_s (all unsigned)

# Words that may not appear as a token of any key name in a public JSON/JS file.
FORBIDDEN_TOKENS = {"along", "signed", "arc", "radial", "cross", "da", "tau", "ahead", "behind",
                    "lead", "lag", "early", "late"}
# Text that may not appear anywhere in a public JS/HTML file (bundle or page).
FORBIDDEN_TEXT = ("timing_signed", "along_arc", "along_km", "radial_km", "cross_km", "da_km")


class PublicGuardError(Exception):
    pass


def _tokens(key):
    return {t for t in re.split(r"[^a-z0-9]+", str(key).lower()) if t}


def check_keys(obj, where, path=""):
    """Recursively reject any dict key that has a forbidden token."""
    if isinstance(obj, dict):
        for k, v in obj.items():
            bad = _tokens(k) & FORBIDDEN_TOKENS
            if bad:
                raise PublicGuardError(f"{where}: key '{path}/{k}' has forbidden word {sorted(bad)}")
            check_keys(v, where, f"{path}/{k}")
    elif isinstance(obj, list):
        for v in obj:
            check_keys(v, where, path + "[]")


def check_summary(obj, where="summary"):
    check_keys(obj, where)
    for i, w in enumerate(obj.get("worst20", []) or []):
        extra = set(w) - set(PUBLIC_WORST20_KEYS)
        if extra:
            raise PublicGuardError(f"{where}: worst20[{i}] has keys outside the allow-list: {sorted(extra)}")


def check_csv_header(fieldnames, name, where=None):
    allow = CSV_ALLOW.get(name)
    where = where or name
    if allow is None:
        raise PublicGuardError(f"{where}: CSV file '{name}' is not on the public allow-list")
    extra = [c for c in (fieldnames or []) if c not in allow]
    if extra:
        raise PublicGuardError(f"{where}: columns outside the allow-list: {extra}")


def project_csv_rows(fieldnames, rows, name):
    """Return (columns, rows) keeping only allow-listed columns, in allow-list order."""
    allow = CSV_ALLOW[name]
    cols = [c for c in allow if c in (fieldnames or [])]
    return cols, [{c: r.get(c, "") for c in cols} for r in rows]


def public_summary(summary):
    """Copy of summary.json for public use: no local paths, no signed fields."""
    def strip(o):
        if isinstance(o, dict):
            return {k: strip(v) for k, v in o.items() if k not in ("path", "roots")}
        if isinstance(o, list):
            return [strip(v) for v in o]
        return o
    s = strip(summary)
    s = {k: v for k, v in s.items() if not (_tokens(k) & FORBIDDEN_TOKENS)}
    if "worst20" in s:
        s["worst20"] = [{k: v for k, v in w.items() if k in PUBLIC_WORST20_KEYS} for w in s["worst20"]]  # keeps key order
    check_summary(s, "public_summary")
    return s


def check_core(core, where="data-core.js"):
    extra = set(core) - set(CORE_KEYS)
    if extra:
        raise PublicGuardError(f"{where}: top-level keys outside the allow-list: {sorted(extra)}")
    check_keys(core, where)
    check_summary(core.get("summary", {}), where + ":summary")
    n = len(core["obj"]["name"])
    tf = base64.b64decode(core["tf"])
    if len(tf) != 4 * TF_COLS * n:
        raise PublicGuardError(f"{where}: tf has {len(tf) // 4} floats for {n} objects; expected {TF_COLS} per object")


def _load_js_object(path, prefix):
    txt = open(path, encoding="utf-8").read().strip()
    if not txt.startswith(prefix) or not txt.endswith(";"):
        raise PublicGuardError(f"{path}: unexpected format")
    return json.loads(txt[len(prefix):-1])


def check_file(path):
    base = os.path.basename(path)
    low = base.lower()
    if low.endswith(".csv"):
        with open(path, newline="", encoding="utf-8") as f:
            check_csv_header(next(csv.reader(f), []), base, path)
    elif low.endswith(".json"):
        obj = json.load(open(path, encoding="utf-8"))
        if base == "summary.json":
            check_summary(obj, path)
        else:
            check_keys(obj, path)
    elif base == "data-core.js":
        check_core(_load_js_object(path, "window.OST_DATA="), path)
    elif base == "orbits.js":
        o = _load_js_object(path, "window.OST_ORBITS=")
        if set(o) != {"t_ref", "np", "f32"}:
            raise PublicGuardError(f"{path}: unexpected keys {sorted(o)}")
    elif low.endswith((".js", ".html")):
        txt = open(path, encoding="utf-8", errors="replace").read()
        for w in FORBIDDEN_TEXT:
            if w in txt:
                raise PublicGuardError(f"{path}: contains forbidden text '{w}'")


def check_paths(paths):
    """Check files and directories (recursively; .git and node_modules are skipped)."""
    n = 0
    for p in paths:
        if os.path.isdir(p):
            for root, dirs, files in os.walk(p):
                dirs[:] = [d for d in dirs if d not in (".git", "node_modules")]
                for fn in sorted(files):
                    check_file(os.path.join(root, fn)); n += 1
        elif os.path.exists(p):
            check_file(p); n += 1
        else:
            raise PublicGuardError(f"{p}: not found")
    return n


def main(argv):
    if len(argv) < 3 or argv[1] != "check":
        print(__doc__); return 2
    try:
        n = check_paths(argv[2:])
    except PublicGuardError as e:
        print("PUBLIC GUARD FAILED:", e, file=sys.stderr)
        return 1
    print(f"public guard ok ({n} files checked)")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
