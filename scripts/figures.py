import json, numpy as np, pandas as pd, matplotlib
matplotlib.use("Agg"); import matplotlib.pyplot as plt
from matplotlib.collections import LineCollection
from pathlib import Path
R = Path(__file__).resolve().parents[1]; MO = R/"out/mds"
W = json.load(open(MO/"warp.json")); M = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()
FITS = ["annual"] + [f"{i+1:02d}_{m}" for i, m in enumerate(M)]
summ = pd.read_csv(MO/"summary.csv").set_index("fit")
LBL = ["ISF","BAB","MCT","KDH","LHR","DEL","AGR","SUR","GOA","CLT","COL","MSP","HUG","DHK","SYR","ACH","MLK","ADN","MOC","JED","MOM","KLT","GWD","THA","TRM","PAT"]
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 7})
def lines(arr, off):
    a = np.array(arr).reshape(-1, 2); return [a[off[i]:off[i+1]] for i in range(len(off)-1)]
def draw(ax, d, title, nodes_xy, stress=None, label=True, small=False):
    ax.add_collection(LineCollection(lines(d["grat"], W["grat_off"]), colors="#d9d4c7", lw=0.3))
    ax.add_collection(LineCollection(lines(d["land"], W["rings_off"]), colors="#6b5e4a", lw=0.5 if small else 0.7))
    xy = np.array(nodes_xy).reshape(-1, 2)
    c = stress if stress is not None else "#1d3557"
    sc = ax.scatter(xy[:,0], xy[:,1], s=6 if small else 14, c=c, cmap="YlOrRd", vmin=0.05, vmax=0.25, zorder=3, edgecolors="#333", linewidths=0.2)
    if label:
        for i, k in enumerate(ids):
            if k in LBL: ax.annotate(k, xy[i], fontsize=5 if small else 6.5, xytext=(2, 2), textcoords="offset points")
    ax.set_aspect("equal"); ax.autoscale(); ax.set_xticks([]); ax.set_yticks([])
    for s in ax.spines.values(): s.set_color("#ccc")
    ax.set_title(title, fontsize=8 if small else 10, loc="left")
    return sc
c0 = pd.read_csv(MO/"coords_annual.csv"); ids = list(c0.id)
st = pd.read_csv(MO/"node_stress.csv").pivot(index="id", columns="fit", values="local_stress").loc[ids]
# 1 annual: geography vs time map
fig, axs = plt.subplots(1, 2, figsize=(15, 6.2), dpi=150)
draw(axs[0], W["geo"], "Geography (equirectangular, km)", W["geo"]["nodes"])
sc = draw(axs[1], W["fits"]["annual"], f"Time map, annual mean  |  stress-1 {summ.loc['annual','stress1']:.3f}  |  1 day = {summ.loc['annual','km_per_day']:.0f} km of map", W["fits"]["annual"]["nodes"], st["annual"].values)
fig.colorbar(sc, ax=axs[1], fraction=0.025, label="local stress (fit failure)")
x0, y0 = np.array(W["fits"]["annual"]["nodes"]).reshape(-1,2).min(0)
axs[1].plot([x0, x0+30*summ.loc["annual","km_per_day"]], [y0-150]*2, color="k", lw=2); axs[1].annotate("30 days", (x0, y0-120), fontsize=7)
plt.tight_layout(); plt.savefig(MO/"fig1_annual_time_map.png"); plt.close()
# 2 small multiples, common scale
fig, axs = plt.subplots(3, 4, figsize=(16, 10.5), dpi=140)
allxy = np.vstack([np.array(W["fits"][f]["land"]).reshape(-1,2) for f in FITS[1:]])
lo, hi = np.percentile(allxy, 0.5, 0), np.percentile(allxy, 99.5, 0)
for k, ax in enumerate(axs.ravel()):
    f = FITS[k+1]
    draw(ax, W["fits"][f], f"{M[k]}  stress {summ.loc[f,'stress1']:.2f}  median trip {summ.loc[f,'median_time_days']:.0f} d", W["fits"][f]["nodes"], st[f].values, label=True, small=True)
    ax.set_xlim(lo[0], hi[0]); ax.set_ylim(lo[1], hi[1])
fig.suptitle("Monthly time maps on one scale (departure on the 15th). Larger map = slower world. Dot colour = local stress.", x=0.01, ha="left", fontsize=11)
plt.tight_layout(); plt.savefig(MO/"fig2_monthly_small_multiples.png"); plt.close()
# 3 stress on geography with worst pair residuals
p = pd.read_csv(MO/"pair_residuals_annual.csv"); g = np.array(W["geo"]["nodes"]).reshape(-1,2); ix = {k:i for i,k in enumerate(ids)}
fig, ax = plt.subplots(figsize=(11, 6.5), dpi=150)
ax.add_collection(LineCollection(lines(W["geo"]["land"], W["rings_off"]), colors="#8a8070", lw=0.6))
for sub, col, lab in ((p.tail(60), "#c0392b", "takes longer than the map shows (pulled too close)"), (p.head(60), "#2471a3", "faster than the map shows (pushed too far)")):
    segs = [[g[ix[a]], g[ix[b]]] for a, b in zip(sub.a, sub.b)]
    ax.add_collection(LineCollection(segs, colors=col, lw=0.6, alpha=0.55, label=lab))
sc = ax.scatter(g[:,0], g[:,1], c=st["annual"].values, cmap="YlOrRd", vmin=0.05, vmax=0.2, s=22, edgecolors="#333", linewidths=0.3, zorder=3)
for i, k in enumerate(ids):
    if k in LBL: ax.annotate(k, g[i], fontsize=6.5, xytext=(2,2), textcoords="offset points")
ax.set_aspect("equal"); ax.autoscale(); ax.set_xticks([]); ax.set_yticks([]); ax.legend(loc="lower left", fontsize=7, frameon=False)
fig.colorbar(sc, ax=ax, fraction=0.025, label="local stress, annual")
ax.set_title("Where the flat time map fails: 60 worst pairs each way, on real geography", loc="left", fontsize=10)
plt.tight_layout(); plt.savefig(MO/"fig3_stress_on_geography.png"); plt.close()
print("ok")
