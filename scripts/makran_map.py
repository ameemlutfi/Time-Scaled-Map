"""
The Indian Ocean world seen from the Makran coast.

Every place keeps its true compass bearing from Gwadar, and its distance from the
centre is the travel time from Gwadar (annual mean of the twelve monthly departures,
merchant profile, model v2). Rings are days. The coastline is moved the same way:
each vertex keeps its bearing, and its travel time comes from interpolating the
places' slowness (days per great-circle km) across the map, so the coast passes
exactly through the places.

Writes out/makran/makran_time_map.png (and .pdf), out/makran/from_gwadar.csv
"""
import json, math
from pathlib import Path
import numpy as np, pandas as pd, geopandas as gpd
from shapely.geometry import box, MultiPolygon, LineString
from scipy.interpolate import griddata
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.collections import LineCollection
import matplotlib.patheffects as pe

ROOT = Path(__file__).resolve().parents[1]; OUT = ROOT / "out" / "makran"; OUT.mkdir(parents=True, exist_ok=True)
ORIGIN = "GWD"
M = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()
nodes = pd.read_csv(ROOT / "data/nodes.csv")
ids = list(pd.read_csv(ROOT / "out/tt_annual_mean.csv", index_col=0).columns)
nodes = nodes.set_index("id").loc[ids].reset_index()
T = np.load(ROOT / "out/tt_all_months.npy"); Wt = np.load(ROOT / "out/wait_all_months.npy")
o = ids.index(ORIGIN)
lat0, lon0 = nodes.lat[o], nodes.lon[o]

def bearing_dist(lat, lon):
    p1, p2 = math.radians(lat0), np.radians(lat); dl = np.radians(lon - lon0)
    x = np.sin(dl) * np.cos(p2); y = math.cos(p1) * np.sin(p2) - math.sin(p1) * np.cos(p2) * np.cos(dl)
    brg = np.arctan2(x, y)                                    # radians, clockwise from north
    a = np.sin((p2 - p1) / 2) ** 2 + math.cos(p1) * np.cos(p2) * np.sin(dl / 2) ** 2
    d = 2 * 6371 * np.arcsin(np.sqrt(a))
    return brg, d

out_t = T[:, o, :]; back_t = T[:, :, o]; out_w = Wt[:, o, :]
mean_t = out_t.mean(0); mean_w = out_w.mean(0)
brg, dist = bearing_dist(nodes.lat.values, nodes.lon.values)
tab = pd.DataFrame(dict(id=ids, place=nodes.name, km_great_circle=dist.round(0), days_from_gwadar_mean=mean_t.round(1),
                        best_month=[M[i] for i in out_t.argmin(0)], days_best=out_t.min(0).round(1),
                        worst_month=[M[i] for i in out_t.argmax(0)], days_worst=out_t.max(0).round(1),
                        of_which_waiting_mean=mean_w.round(1), days_back_to_gwadar_mean=back_t.mean(0).round(1),
                        bearing_deg=(np.degrees(brg) % 360).round(0)))
tab = tab[tab.id != ORIGIN].sort_values("days_from_gwadar_mean")
tab.to_csv(OUT / "from_gwadar.csv", index=False)

# ------------------------------------------------------------- polar placement
def place(b, t): return np.c_[t * np.sin(b), t * np.cos(b)]        # x east, y north, radius = days
P = place(brg, mean_t); P[o] = 0
# slowness field in an azimuthal equidistant frame centred on Gwadar
XY = np.c_[dist * np.sin(brg), dist * np.cos(brg)]
mask = np.arange(len(ids)) != o
slow = mean_t[mask] / dist[mask]

BOX = (30, -8, 106, 36)
land = gpd.read_file(__import__("os").environ.get("NE_LAND_50M", str(ROOT / "data" / "ne_50m_land.geojson"))).clip(box(*BOX))
rings = []
for g in land.geometry:
    for p in (g.geoms if isinstance(g, MultiPolygon) else [g]):
        if p.area < 0.15: continue
        ring = np.array(LineString(p.simplify(0.08).exterior.coords).segmentize(0.25).coords)
        onb = (np.abs(ring[:,0]-BOX[0])<1e-6)|(np.abs(ring[:,0]-BOX[2])<1e-6)|(np.abs(ring[:,1]-BOX[1])<1e-6)|(np.abs(ring[:,1]-BOX[3])<1e-6)
        run = []
        for pt, b in zip(ring, onb):
            if b:
                if len(run) > 1: rings.append(np.array(run))
                run = []
            else: run.append(pt)
        if len(run) > 1: rings.append(np.array(run))
segs = []
for r in rings:
    b, d = bearing_dist(r[:,1], r[:,0])
    xy = np.c_[d * np.sin(b), d * np.cos(b)]
    s = griddata(XY[mask], slow, xy, method="linear")       # NaN outside the hull of places: not drawn
    pts = place(b, s * d)
    ok = ~np.isnan(s)
    run = []
    for q, k in zip(pts, ok):
        if k: run.append(q)
        else:
            if len(run) > 1: segs.append(np.array(run))
            run = []
    if len(run) > 1: segs.append(np.array(run))

# ------------------------------------------------------------- figure
INK, MUTED, COAST, RING = "#1a1a1a", "#6b6b6b", "#8a7f6c", "#d8d3c8"
fig, ax = plt.subplots(figsize=(11, 11), dpi=170)
rmax = float(np.ceil(np.nanmax(mean_t) / 20) * 20)
for r in range(20, int(rmax) + 1, 20):
    ax.add_patch(plt.Circle((0, 0), r, fill=False, color=RING, lw=0.8 if r % 60 else 1.2, zorder=0))
    ax.annotate(f"{r} days", (0, r), xytext=(3, 2), textcoords="offset points", fontsize=7.5, color=MUTED)
for deg, lab in [(0, "N"), (45, "NE"), (90, "E"), (135, "SE"), (180, "S"), (225, "SW"), (270, "W"), (315, "NW")]:
    b = math.radians(deg)
    ax.plot([0, rmax * math.sin(b)], [0, rmax * math.cos(b)], color=RING, lw=0.6, zorder=0)
    ax.annotate(lab, ((rmax + 5) * math.sin(b), (rmax + 5) * math.cos(b)), ha="center", va="center", fontsize=9, color=MUTED)
ax.add_collection(LineCollection(segs, colors=COAST, lw=0.7, zorder=1))
swing = out_t.max(0) - out_t.min(0)
from matplotlib.colors import LinearSegmentedColormap
cmap = LinearSegmentedColormap.from_list("ramp", ["#cce3fd", "#84b9f3", "#338ced", "#1b64be", "#0e3d7e"])
sc = ax.scatter(P[mask,0], P[mask,1], s=32, c=swing[mask], cmap=cmap, vmin=0, vmax=90, edgecolor="#0f4a96", lw=0.6, zorder=3)
ax.scatter([0], [0], s=90, marker="*", color="#f47230", edgecolor=INK, lw=0.5, zorder=4)
ax.annotate("Gwadar", (0, 0), xytext=(9, -17), textcoords="offset points", fontsize=10, weight="bold", color=INK)
LABEL = {"ISF":(4,3),"SHZ":(4,3),"KRM":(4,3),"HRM":(-40,4),"BSR":(-32,-10),"MCT":(-44,-8),"KEC":(4,3),"KLT":(4,3),"KDH":(4,3),"KBL":(4,3),
         "LHR":(4,3),"MUL":(4,-9),"THA":(4,4),"DEL":(4,3),"AGR":(4,3),"AHM":(4,3),"SUR":(4,3),"DIU":(-22,-10),"GOA":(5,0),"CLT":(5,0),
         "COL":(5,-4),"MSP":(4,3),"HUG":(4,-9),"DHK":(4,3),"PAT":(4,3),"SYR":(4,3),"ACH":(-26,4),"MLK":(4,3),"ADN":(4,3),"MOC":(-36,3),
         "JED":(4,4),"SOC":(4,3),"MOM":(4,-9),"MOG":(4,3),"ZFR":(4,3),"SAN":(-38,-6),"MLE":(4,3),"SXR":(4,3),"AYU":(4,3),"MAL":(4,3)}
for i, k in enumerate(ids):
    if k in LABEL and i != o:
        ax.annotate(nodes.name[i], P[i], xytext=LABEL[k], textcoords="offset points", fontsize=7.5, color=INK, zorder=5,
                    path_effects=[pe.withStroke(linewidth=2.4, foreground="white")])
ax.set_aspect("equal"); lim = rmax + 10
ax.set_xlim(-lim, lim); ax.set_ylim(-lim, lim + 4); ax.axis("off")
ax.text(-lim, lim + 16, "The Indian Ocean world from the Makran coast", fontsize=16, color=INK, ha="left", va="bottom")
ax.text(-lim, lim + 14, "Each place keeps its compass bearing from Gwadar. Its distance from the centre is the travel time from Gwadar, "
        "the mean of twelve departures,\none on the 15th of each month, for a merchant (model v2). The coastline is moved by the same rule. "
        "Darker dots: larger gap between the best and worst month.", fontsize=8.5, color=MUTED, ha="left", va="top")
cb = fig.colorbar(sc, ax=ax, fraction=0.022, pad=0.01, shrink=0.45)
cb.set_label("worst month minus best month (days)", fontsize=8, color=MUTED); cb.ax.tick_params(labelsize=7, colors=MUTED)
cb.outline.set_visible(False)
fig.savefig(OUT / "makran_time_map.png", bbox_inches="tight"); fig.savefig(OUT / "makran_time_map.pdf", bbox_inches="tight")
print(tab.head(12).to_string(index=False)); print("...", len(tab), "places; furthest:", tab.tail(3).place.tolist())
