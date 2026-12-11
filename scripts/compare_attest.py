"""Compare attested journeys with the model travel times.

Reads attest/attestations.jsonl, data/nodes.csv, attest/places_extra.csv and
out/tt_all_months.npy, out/wait_all_months.npy. Writes
attest/attestations.csv, attest/attestations_with_model.csv,
attest/coverage_summary.csv and attest/attested_vs_model.png.

Model basis: the dated month when season_month is known, otherwise the best
month (shortest model time). Places that are not model nodes are matched to the
nearest node within PROXY_KM and flagged in the proxy column.
"""
import json, math, re
import numpy as np, pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT = str(__import__("pathlib").Path(__file__).resolve().parents[1])
PROXY_KM = 100
recs = [json.loads(l) for l in open(f"{ROOT}/attest/attestations.jsonl")]
df = pd.DataFrame(recs)
nodes = pd.read_csv(f"{ROOT}/data/nodes.csv")
extra = pd.read_csv(f"{ROOT}/attest/places_extra.csv")
order = list(pd.read_csv(f"{ROOT}/out/tt_annual_mean.csv", index_col=0).columns)
idx = {k: i for i, k in enumerate(order)}
tt = np.load(f"{ROOT}/out/tt_all_months.npy")
wt = np.load(f"{ROOT}/out/wait_all_months.npy")
coord = {r.id: (r.lat, r.lon) for r in nodes.itertuples()}
coord.update({r.id: (r.lat, r.lon) for r in extra.itertuples()})

def hav(a, b):
    (la1, lo1), (la2, lo2) = a, b
    p = math.pi / 180
    h = math.sin((la2 - la1) * p / 2) ** 2 + math.cos(la1 * p) * math.cos(la2 * p) * math.sin((lo2 - lo1) * p / 2) ** 2
    return 2 * 6371 * math.asin(math.sqrt(h))

def to_model(pid):
    if not isinstance(pid, str) or not pid:
        return None, ""
    if pid in idx:
        return pid, ""
    if pid not in coord:
        return None, ""
    best = min(order, key=lambda n: hav(coord[pid], coord[n]))
    d = hav(coord[pid], coord[best])
    return (best, f"{pid}->{best} {d:.0f} km") if d <= PROXY_KM else (None, f"{pid}: nearest node {best} {d:.0f} km, not used")

rows = []
for r in recs:
    mo, po = to_model(r.get("origin_id"))
    md, pd_ = to_model(r.get("destination_id"))
    out = dict(model_origin=mo or "", model_destination=md or "", proxy="; ".join(x for x in (po, pd_) if x))
    note = (r.get("notes") or "")
    excl = any(k in note for k in ("SUPERSEDED", "UPPER BOUND", "SLOW CARAVAN", "IMPLAUSIBLE", "DETOUR"))
    out["exclude_from_fit"] = excl
    dur = r.get("duration_days")
    try:
        dur = float(dur)
    except (TypeError, ValueError):
        dur = None
    if mo and md and mo != md and dur:
        i, j = idx[mo], idx[md]
        sm = r.get("season_month")
        try:
            m = int(float(sm))
        except (TypeError, ValueError):
            m = None
        if m:
            v, w, basis = tt[m - 1, i, j], wt[m - 1, i, j], f"month {m} (dated)"
        else:
            k = int(np.argmin(tt[:, i, j]))
            v, w, basis = tt[k, i, j], wt[k, i, j], f"best month {k + 1}"
        if np.isfinite(v) and v > 0:
            out.update(model_days=round(float(v), 1), model_wait_days=round(float(w), 1), model_basis=basis,
                       ratio_attested_to_model=round(dur / float(v), 2))
    y = r.get("year")
    try:
        y = int(y)
    except (TypeError, ValueError):
        y = None
    out["in_window"] = bool(y and 1150 <= y <= 1750)
    mode = (r.get("mode") or "").lower()
    out["mode_class"] = "sea" if mode.startswith("sea") else ("river" if mode.startswith("river") else "land")
    rows.append(out)

full = pd.concat([df, pd.DataFrame(rows)], axis=1)
ev = ROOT + "/out/calibration_v2/records_eval.csv"
import os
if os.path.exists(ev):   # profile-aware v2 comparison from scripts/calibrate.py
    e = pd.read_csv(ev)[["rec_id", "profile", "model_days_v1", "ratio_v1", "model_days_v2", "ratio_v2", "ratio_cv"]]
    e = e.rename(columns={"profile": "v2_profile", "model_days_v2": "v2_model_days", "ratio_v2": "v2_ratio_in_sample",
                          "ratio_cv": "v2_ratio_journey_left_out", "model_days_v1": "v1_model_days", "ratio_v1": "v1_ratio"})
    full = full.merge(e, on="rec_id", how="left")
full.to_csv(f"{ROOT}/attest/attestations.csv", index=False, columns=list(df.columns))
full.to_csv(f"{ROOT}/attest/attestations_with_model.csv", index=False)

# coverage summary
cat = {"M": "merchant", "T": "traveller", "A": "army", "N": "navigator / fleet", "R": "religious", "C": "courier"}
cs = [("Records", len(full))]
cs += [(f"category {k} ({v})", int((full.category == k).sum())) for k, v in cat.items()]
cs += [(f"grade {g}", int((full.grade == g).sum())) for g in "ABCD"]
cs += [(f"verified {v}", int((full.verified == v).sum())) for v in ("V0", "V1", "V2")]
yrs = pd.to_numeric(full.year, errors="coerce")
for c in range(12, 20):
    n = int(((yrs >= (c - 1) * 100) & (yrs < c * 100)).sum())
    cs.append((f"{c}th century", n))
cs.append(("outside 1150-1750 window (flagged)", int((~full.in_window).sum())))
cs.append(("superseded, upper bound or flagged implausible", int(full.exclude_from_fit.sum())))
comp = full[full.ratio_attested_to_model.notna()] if "ratio_attested_to_model" in full else full.iloc[0:0]
use = comp[~comp.exclude_from_fit]
cs.append(("comparable with model", len(comp)))
cs.append(("comparable and used in calibration", len(use)))
for mc in ("land", "sea", "river"):
    s = use[use.mode_class == mc].ratio_attested_to_model
    if len(s):
        cs.append((f"{mc}: n", len(s)))
        cs.append((f"{mc}: median ratio attested/model", round(float(s.median()), 2)))
        cs.append((f"{mc}: IQR", f"{s.quantile(.25):.2f} to {s.quantile(.75):.2f}"))
pd.DataFrame(cs, columns=["measure", "count"]).to_csv(f"{ROOT}/attest/coverage_summary.csv", index=False)

# figure
fig, ax = plt.subplots(figsize=(7.2, 6.4), dpi=150)
style = {"land": ("#8c5a2b", "o"), "sea": ("#1f5f8b", "s"), "river": ("#2a8c6a", "^")}
for mc, (c, mk) in style.items():
    s = use[use.mode_class == mc]
    ax.scatter(s.model_days, s.duration_days.astype(float), c=c, marker=mk, s=28, alpha=.8, label=f"{mc} (n={len(s)})", edgecolor="white", linewidth=.4)
lim = [0.5, 400]
ax.plot(lim, lim, color="#444", lw=.8)
for f in (0.5, 2):
    ax.plot(lim, [x * f for x in lim], color="#999", lw=.6, ls="--")
ax.set_xscale("log"); ax.set_yscale("log"); ax.set_xlim(lim); ax.set_ylim(lim)
ax.set_xlabel("model travel time (days)"); ax.set_ylabel("attested travel time (days)")
ax.set_title("Attested journeys against the v2 model (merchant profile), passes 1 and 2", fontsize=10)
ax.legend(frameon=False, fontsize=8, loc="upper left")
for sp in ("top", "right"):
    ax.spines[sp].set_visible(False)
fig.tight_layout(); fig.savefig(f"{ROOT}/attest/attested_vs_model.png")
print(pd.DataFrame(cs).to_string(index=False, header=False))
