"""Shared helpers for reading the attestation register against the model."""
import json, math, re
import pandas as pd
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PROXY_KM = 100
# records whose figures were used to build the model (chains, attested river legs,
# calibration checks): in sample by construction, never used to fit or to test
USED_IN_MODEL = {"TAV-01","TAV-02","TAV-03","TAV-04","TAV-05","TAV-06","TAV-10","TAV-12","FIN-04"}
EXCLUDE_WORDS = ("SUPERSEDED", "UPPER BOUND", "SLOW CARAVAN", "IMPLAUSIBLE", "DETOUR")
GRADE_W = {"A": 1.0, "B": 0.8, "C": 0.5, "D": 0.3}

def load_register():
    return [json.loads(l) for l in open(ROOT/"attest/attestations.jsonl")]

def julian_offset(y):
    if y < 1300: return 7
    if y < 1400: return 8
    if y < 1500: return 9
    if y < 1700: return 10
    return 11

def greg_doy(date_str, calendar):
    """0-based day of year (non-leap) in the Gregorian calendar, or None"""
    if not isinstance(date_str, str): return None
    m = re.search(r"(\d{4})-(\d{2})-(\d{2})", date_str)
    if not m: return None
    y, mo, d = map(int, m.groups())
    ts = pd.Timestamp(2001, mo, min(d, 28 if mo == 2 else d))
    cal = (calendar or "").lower()
    gregorian = cal.startswith("gregorian") and "julian" not in cal
    if not gregorian:
        ts = ts + pd.Timedelta(days=julian_offset(y))
    return int(ts.dayofyear) - 1

def hav(a, b):
    (la1, lo1), (la2, lo2) = a, b
    p = math.pi / 180
    h = math.sin((la2 - la1) * p / 2) ** 2 + math.cos(la1 * p) * math.cos(la2 * p) * math.sin((lo2 - lo1) * p / 2) ** 2
    return 2 * 6371 * math.asin(math.sqrt(h))

class Places:
    def __init__(self, node_ids):
        nodes = pd.read_csv(ROOT/"data/nodes.csv"); extra = pd.read_csv(ROOT/"attest/places_extra.csv")
        self.coord = {r.id: (r.lat, r.lon) for r in extra.itertuples()}
        self.coord.update({r.id: (r.lat, r.lon) for r in nodes.itertuples()})
        self.nodes = list(node_ids)
    def to_model(self, pid):
        if not isinstance(pid, str) or not pid: return None, ""
        if pid in self.nodes: return pid, ""
        if pid not in self.coord: return None, ""
        best = min(self.nodes, key=lambda n: hav(self.coord[pid], self.coord[n]))
        d = hav(self.coord[pid], self.coord[best])
        return (best, f"{pid}->{best} {d:.0f} km") if d <= PROXY_KM else (None, f"{pid}: nearest node {best} {d:.0f} km, not used")

def profile_of(r):
    party = " ".join(str(r.get(k) or "") for k in ("party", "traveller", "notes")).lower()
    if r["rec_id"].startswith("AKB"): return "army_forced"
    if r.get("category") == "A": return "army_full"
    if r.get("category") == "C" or re.search(r"\bcourier|\bpost\b|dak\b", str(r.get("party") or "").lower()): return "courier"
    if re.search(r"\bcarts?\b|banjara|oxen|bullock", party): return "cart"
    return "merchant"

def usable(r):
    note = r.get("notes") or ""
    if r["rec_id"] in USED_IN_MODEL: return False, "used to build the model"
    if any(w in note for w in EXCLUDE_WORDS): return False, "flagged in register"
    try:
        if not float(r.get("duration_days")) > 0: return False, "no duration"
    except (TypeError, ValueError):
        return False, "no duration"
    return True, ""

def weight(r):
    w = GRADE_W.get(r.get("grade"), 0.3)
    if str(r.get("rounded")) in ("1", "True", "true"): w *= 0.8
    y = r.get("year")
    try:
        if int(y) > 1750: w *= 0.5   # pre-mechanised but outside the window (Pottinger 1810)
    except (TypeError, ValueError):
        pass
    return w
