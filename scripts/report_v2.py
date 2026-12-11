"""Before and after report for model v2: accuracy table, figure, matrix changes."""
import json
from pathlib import Path
import numpy as np, pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parents[1]
C = ROOT / "out" / "calibration_v2"
w = pd.read_csv(C / "records_eval.csv")
u = w[w.usable].copy()
VERS = [("ratio_v1", "v1 as delivered"), ("ratio_v2u", "v2 structure, v1 rates"),
        ("ratio_v2", "v2 fitted, in sample"), ("ratio_cv", "v2 fitted, journey left out")]
both = u.dropna(subset=[c for c, _ in VERS])

def metrics(s):
    l = np.log(s.dropna())
    return dict(n=len(l), median_ratio=round(float(np.exp(l.median())), 2), median_abs_log_error=round(float(l.abs().median()), 3),
                within_x1_5=round(float((l.abs() < np.log(1.5)).mean()), 2), within_x2=round(float((l.abs() < np.log(2)).mean()), 2))
rows = []
for scope, df in [("all", both)] + [(m, both[both["mode"] == m]) for m in ("land", "sea", "river", "any")] + \
                 [(f"profile {p}", both[(both.profile == p) & (both["mode"] != "sea")]) for p in ("merchant", "cart", "army_full", "army_forced", "courier")]:
    if not len(df): continue
    for c, lab in VERS:
        rows.append(dict(scope=scope, version=lab, **metrics(df[c])))
acc = pd.DataFrame(rows); acc.to_csv(C / "accuracy.csv", index=False)
print(acc.to_string(index=False))
print("records usable", len(u), "comparable in all four versions", len(both))
# records only comparable in v2 (new nodes, new routes)
new = u[u.ratio_v1.isna() & u.ratio_cv.notna()]
print("newly comparable in v2:", ", ".join(new.rec_id))

# ---------------- figure: v1 against v2 out of sample
COL = {"land": ("#257de0", "o"), "sea": ("#f47230", "s"), "river": ("#00b894", "^"), "any": ("#f2a600", "D")}
fig, axes = plt.subplots(1, 2, figsize=(10.5, 5.2), dpi=150, sharey=True)
for ax, (col, mcol, title) in zip(axes, [("ratio_v1", "model_days_v1", "v1 model as delivered"),
                                          ("ratio_cv", None, "v2 fitted, each journey left out of its own fit")]):
    d = u.dropna(subset=["ratio_v1", "ratio_cv"])
    model = d["attested"] / d[col]
    for m, (c, mk) in COL.items():
        s = d["mode"] == m
        if not s.any(): continue
        ax.scatter(model[s], d.attested[s], c=c, marker=mk, s=26, alpha=.85, edgecolor="white", linewidth=.5, label=f"{ {'any': 'mode not stated or mixed'}.get(m, m)} (n={s.sum()})")
    lim = [0.7, 250]
    ax.plot(lim, lim, color="#555", lw=.8)
    for f in (1/1.5, 1.5):
        ax.plot(lim, [x * f for x in lim], color="#aaa", lw=.6, ls="--")
    ax.set_xscale("log"); ax.set_yscale("log"); ax.set_xlim(lim); ax.set_ylim(lim)
    met = metrics(d[col])
    ax.set_title(title, fontsize=10, loc="left")
    ax.text(0.98, 0.04, f"within a factor of 1.5: {met['within_x1_5']:.0%}\nmedian error factor: {np.exp(met['median_abs_log_error']):.2f}",
            transform=ax.transAxes, ha="right", va="bottom", fontsize=9, color="#333")
    ax.set_xlabel("model travel time (days)")
    for sp in ("top", "right"): ax.spines[sp].set_visible(False)
    ax.grid(color="#eee", lw=.5)
axes[0].set_ylabel("attested travel time (days)")
axes[0].legend(frameon=False, fontsize=8.5, loc="upper left")
fig.suptitle(f"Attested journeys against the model, the same {len(u.dropna(subset=['ratio_v1','ratio_cv']))} records in both panels (dashed lines: a factor of 1.5 either way)", fontsize=10.5, x=0.01, ha="left")
fig.tight_layout(); fig.savefig(C / "before_after.png")

# ---------------- matrix change v1 -> v2 on the shared nodes
ids1 = list(pd.read_csv(ROOT / "out/v1_baseline/tt_annual_mean.csv", index_col=0).columns)
ids2 = list(pd.read_csv(ROOT / "out/tt_annual_mean.csv", index_col=0).columns)
T1 = np.load(ROOT / "out/v1_baseline/tt_all_months.npy"); T2 = np.load(ROOT / "out/tt_all_months.npy")
ix = [ids2.index(i) for i in ids1]
T2s = T2[:, ix][:, :, ix]
off = ~np.eye(len(ids1), dtype=bool)
r = (T2s / np.where(T1 > 0, T1, np.nan))[:, off]
ch = dict(pairs=int(off.sum()), months=12, median_ratio_v2_to_v1=round(float(np.nanmedian(r)), 3),
          share_faster_by_10pct=round(float(np.nanmean(r < 0.9)), 3), share_slower_by_10pct=round(float(np.nanmean(r > 1.1)), 3))
A1, A2 = T1.mean(0), T2s.mean(0)
d = pd.DataFrame([(ids1[i], ids1[j], round(A1[i, j], 1), round(A2[i, j], 1)) for i in range(len(ids1)) for j in range(len(ids1)) if i != j],
                 columns=["from", "to", "v1_annual_mean", "v2_annual_mean"])
d["change_days"] = (d.v2_annual_mean - d.v1_annual_mean).round(1)
d.sort_values("change_days").to_csv(C / "matrix_change_v1_v2.csv", index=False)
json.dump(ch, open(C / "matrix_change_summary.json", "w"), indent=1)
print(ch)
print(d.sort_values("change_days").head(8).to_string(index=False))
print(d.sort_values("change_days").tail(5).to_string(index=False))
