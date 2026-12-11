"""One annual time map (model v2): MDS fit with the coastline rubber-sheeted onto it.
Dot colour = local stress, where the flat map cannot honour that place's travel times.
Writes out/mds/time_map_annual_v2.png and .pdf"""
import json, numpy as np, pandas as pd, matplotlib
matplotlib.use("Agg"); import matplotlib.pyplot as plt
from matplotlib.collections import LineCollection
from matplotlib.colors import LinearSegmentedColormap
import matplotlib.patheffects as pe
from pathlib import Path
R = Path(__file__).resolve().parents[1]; MO = R/"out/mds"
W = json.load(open(MO/"warp.json")); summ = pd.read_csv(MO/"summary.csv").set_index("fit")
c = pd.read_csv(MO/"coords_annual.csv"); ids = list(c.id)
names = pd.read_csv(R/"data/nodes.csv").set_index("id").name
st = pd.read_csv(MO/"node_stress.csv"); st = st[st.fit == "annual"].set_index("id").local_stress.loc[ids]
def lines(arr, off):
    a = np.array(arr).reshape(-1, 2); return [a[off[i]:off[i+1]] for i in range(len(off)-1)]
d = W["fits"]["annual"]; xy = np.array(d["nodes"]).reshape(-1, 2)
kpd = summ.loc["annual", "km_per_day"]
fig, ax = plt.subplots(figsize=(12, 9.5), dpi=170)
ax.add_collection(LineCollection(lines(d["grat"], W["grat_off"]), colors="#e4dfd4", lw=0.4))
ax.add_collection(LineCollection(lines(d["land"], W["rings_off"]), colors="#8a7f6c", lw=0.8))
cmap = LinearSegmentedColormap.from_list("ramp", ["#cce3fd", "#84b9f3", "#338ced", "#1b64be", "#0e3d7e"])
sc = ax.scatter(xy[:,0], xy[:,1], c=st.values, cmap=cmap, vmin=0.05, vmax=0.22, s=30, edgecolor="#0f4a96", lw=0.5, zorder=3)
LBL = {"ISF":(4,3),"SHZ":(4,7),"KRM":(4,3),"HRM":(-6,-14),"BSR":(-34,-4),"MCT":(4,-10),"GWD":(4,3),"KEC":(4,3),"KLT":(4,3),"KDH":(4,3),"KBL":(4,3),
       "LHR":(4,3),"MUL":(4,3),"THA":(4,3),"DEL":(4,3),"AGR":(4,3),"AHM":(4,3),"SUR":(4,3),"GOA":(4,3),"CLT":(4,3),"COL":(4,3),"MSP":(4,3),
       "HUG":(-34,4),"DHK":(4,3),"PAT":(4,3),"SYR":(4,3),"ACH":(4,3),"MLK":(4,3),"ADN":(4,-9),"MOC":(-40,-12),"JED":(-12,8),"MOM":(4,3),
       "MOG":(4,3),"SOC":(4,3),"MLE":(4,3),"SXR":(4,3),"AYU":(4,3),"ZFR":(4,3)}
for i, k in enumerate(ids):
    if k in LBL:
        ax.annotate(names[k], xy[i], xytext=LBL[k], textcoords="offset points", fontsize=7.5, color="#1a1a1a",
                    path_effects=[pe.withStroke(linewidth=2.4, foreground="white")], zorder=4)
ax.set_aspect("equal"); ax.autoscale(); ax.axis("off")
x0, y0 = xy.min(0)
ax.plot([x0, x0 + 30*kpd], [y0 - 200]*2, color="#1a1a1a", lw=2); ax.annotate("30 days", (x0, y0 - 170), fontsize=8)
ax.set_title("The Indian Ocean world drawn by travel time (annual mean, model v2)", loc="left", fontsize=15, color="#1a1a1a", pad=40)
ax.text(0, 1.012, f"Places placed so that map distance best matches travel time between every pair (metric MDS, stress-1 {summ.loc['annual','stress1']:.3f}); "
        f"1 day = {kpd:.0f} km of map. Coastline and graticule\nstretched to follow. Darker dots: the flat map fits that place's travel times worst.",
        transform=ax.transAxes, fontsize=8.5, color="#6b6b6b", va="bottom")
cb = fig.colorbar(sc, ax=ax, fraction=0.022, pad=0.01, shrink=0.45); cb.set_label("local stress (fit failure)", fontsize=8, color="#6b6b6b")
cb.ax.tick_params(labelsize=7, colors="#6b6b6b"); cb.outline.set_visible(False)
fig.savefig(MO/"time_map_annual_v2.png", bbox_inches="tight"); fig.savefig(MO/"time_map_annual_v2.pdf", bbox_inches="tight")
print("ok")
