"""Thin-plate-spline rubber sheet: geographic km frame -> fitted time-map frame.
Exports warped coastline / graticule vertex arrays (same topology for every fit) to out/mds/warp.json."""
import json, numpy as np, pandas as pd, geopandas as gpd
from shapely.geometry import box, Polygon, MultiPolygon, LineString
from scipy.interpolate import RBFInterpolator
from pathlib import Path
R = Path(__file__).resolve().parents[1]; MO = R/"out/mds"
LON0, LAT0, RE = 72.0, 15.0, 6371.0
def proj(lon, lat): return np.c_[RE*np.radians(np.asarray(lon)-LON0)*np.cos(np.radians(LAT0)), RE*np.radians(np.asarray(lat)-LAT0)]
M = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()
FITS = ["annual"] + [f"{i+1:02d}_{m}" for i, m in enumerate(M)]
BOX = (30, -8, 106, 36)
land = gpd.read_file(__import__("os").environ.get("NE_LAND_50M", str(R / "data" / "ne_50m_land.geojson"))).clip(box(*BOX))
rings = []
for g in land.geometry:
    for p in (g.geoms if isinstance(g, MultiPolygon) else [g]):
        if p.area < 0.15: continue
        p = p.simplify(0.12)
        ring = np.array(LineString(p.exterior.coords).segmentize(0.4).coords)
        onb = (np.abs(ring[:,0]-BOX[0])<1e-6)|(np.abs(ring[:,0]-BOX[2])<1e-6)|(np.abs(ring[:,1]-BOX[1])<1e-6)|(np.abs(ring[:,1]-BOX[3])<1e-6)
        run = []
        for pt, b in zip(ring, onb):          # drop the clip-box edges, keep real coast
            if b:
                if len(run) > 1: rings.append(np.array(run))
                run = []
            else: run.append(pt)
        if len(run) > 1: rings.append(np.array(run))
grat = []
for lon in range(30, 107, 5): grat.append(np.c_[np.full(89, lon), np.linspace(-8, 36, 89)])
for lat in range(-5, 36, 5): grat.append(np.c_[np.linspace(30, 106, 153), np.full(153, lat)])
def flat(lines): return np.vstack(lines), np.cumsum([0]+[len(l) for l in lines])
LR, LO = flat(rings); GR, GO = flat(grat)
LRk, GRk = proj(LR[:,0], LR[:,1]), proj(GR[:,0], GR[:,1])
out = {"rings_off": LO.tolist(), "grat_off": GO.tolist(), "fits": {}}
geo = pd.read_csv(MO/"coords_annual.csv")
out["geo"] = {"land": LRk.round(0).astype(int).ravel().tolist(), "grat": GRk.round(0).astype(int).ravel().tolist(),
              "nodes": geo[["x_geo_km","y_geo_km"]].values.round(0).astype(int).ravel().tolist()}
def folds(f):
    xs, ys = np.meshgrid(np.linspace(-4300, 3600, 80), np.linspace(-2600, 2300, 60))
    P = np.c_[xs.ravel(), ys.ravel()]; h = 20.0
    J = (f(P+[h,0])-f(P-[h,0]))[:,0]*(f(P+[0,h])-f(P-[0,h]))[:,1] - (f(P+[h,0])-f(P-[h,0]))[:,1]*(f(P+[0,h])-f(P-[0,h]))[:,0]
    return (J <= 0).mean()
report = []
for tag in FITS:
    c = pd.read_csv(MO/f"coords_{tag}.csv")
    src = c[["x_geo_km","y_geo_km"]].values; dst = c[["x_map_km","y_map_km"]].values
    # Hormuz and Bandar Abbas are 20 km apart: keep both, the smoothing absorbs the conflict
    best = None
    for sm in (1e3, 3e3, 1e4, 3e4, 1e5, 3e5, 1e6, 3e6, 1e7, 3e7):
        f = RBFInterpolator(src, dst, kernel="thin_plate_spline", smoothing=sm)
        fr = folds(f)
        if best is None or fr < best[1] - 1e-9: best = (sm, fr, f)
        if fr < 0.005: break
    sm, fr, f = best
    # folds at the least-smoothed setting = how much the time map tears geographic order
    f0 = RBFInterpolator(src, dst, kernel="thin_plate_spline", smoothing=1e3)
    tear = folds(f0)
    report.append(dict(fit=tag, smoothing=sm, folded_share=round(fr,4), tear_index_exact_fit=round(tear,3),
                       node_rms_km=round(float(np.sqrt(((f(src)-dst)**2).sum(1).mean())),0)))
    out["fits"][tag] = {"land": f(LRk).round(0).astype(int).ravel().tolist(),
                        "grat": f(GRk).round(0).astype(int).ravel().tolist(),
                        "nodes": dst.round(0).astype(int).ravel().tolist()}
json.dump(out, open(MO/"warp.json", "w"), separators=(",", ":"))
pd.DataFrame(report).to_csv(MO/"warp_report.csv", index=False)
print(pd.DataFrame(report).to_string()); print("vertices land", len(LR), "grat", len(GR))
