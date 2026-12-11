"""
Terrain layers for the interactive map: mountain ranges, deserts and rivers.

Source: Natural Earth 10m geography regions (FEATURECLA Range/mtn and Desert) and
10m rivers and lake centrelines (scalerank 7 and above), public domain.
Features are clipped to within about 650 km of a model place, simplified, and
warped onto each season's best fit map with the same thin plate spline method used
for the coast. The page moves them for the view from one place itself.

Reads docs/data.json. Writes docs/terrain.json.
Natural Earth files: NE_DIR (default data/naturalearth), downloaded from
https://github.com/nvkelso/natural-earth-vector/tree/master/geojson
"""
import json, os
from pathlib import Path
import numpy as np, geopandas as gpd
from shapely.geometry import box, Point, Polygon, MultiPolygon, LineString, MultiLineString
from shapely.ops import unary_union
from scipy.interpolate import RBFInterpolator

R = Path(__file__).resolve().parents[1]
NE = Path(os.environ.get("NE_DIR", R / "data" / "naturalearth"))
D = json.load(open(R / "docs/data.json"))
BOX = box(30, -8, 106, 36)
LON0, LAT0, RE = 72.0, 15.0, 6371.0
def proj(lon, lat): return np.c_[RE*np.radians(np.asarray(lon)-LON0)*np.cos(np.radians(LAT0)), RE*np.radians(np.asarray(lat)-LAT0)]

# area within about 650 km of a place (6 degrees, narrowed in longitude by latitude)
near = unary_union([Point(lo, la).buffer(1).buffer(0) for lo, la in zip(D["lon"], D["lat"])])
near = unary_union([Point(lo, la).buffer(5.8, quad_segs=8) for lo, la in zip(D["lon"], D["lat"])]).intersection(BOX)

regions = gpd.read_file(NE / "ne_10m_geography_regions_polys.geojson")
regions = regions[regions.intersects(BOX)]
SKIP = {"PUNJAB", "SAHARA", "LIBYAN DESERT", "WESTERN DESERT", "Negev Desert", "Lebanon Mts.", "KUNLUN MOUNTAINS",
        "Qinling Mountains", "Dalou Mts.", "MITUMBA MTS.", "Ruwenzori Range"}
feats = []
def title(s):
    small = {"of", "al", "el"}
    t = " ".join((w.lower() if w.lower() in small else w.capitalize()) if w.isupper() else w for w in s.replace("’", "'").split())
    return {"Central Bruhui Range": "Central Brahui Range", "Arvalli Ra.": "Aravalli Ra.", "Rub' al Khali": "Rub' al Khali"}.get(t, t)
for r in regions.itertuples():
    if r.FEATURECLA not in ("Range/mtn", "Desert") or r.NAME in SKIP: continue
    g = r.geometry.intersection(near)
    if g.is_empty: continue
    polys = list(g.geoms) if isinstance(g, MultiPolygon) else [g] if isinstance(g, Polygon) else [p for p in getattr(g, "geoms", []) if isinstance(p, Polygon)]
    rings = []
    for p in polys:
        if p.area < 0.3: continue
        ring = np.array(LineString(p.simplify(0.1).exterior.coords).segmentize(0.5).coords)
        if len(ring) >= 4: rings.append(ring)
    if not rings: continue
    lab = g.representative_point()
    feats.append(dict(name=title(r.NAME), kind="mtn" if r.FEATURECLA == "Range/mtn" else "desert", rank=int(r.SCALERANK),
                      rings=rings, label=(lab.x, lab.y)))

rivers = gpd.read_file(NE / "ne_10m_rivers_lake_centerlines.geojson")
rivers = rivers[rivers.intersects(BOX) & (rivers.scalerank <= 7)]
for r in rivers.itertuples():
    g = r.geometry.intersection(near)
    if g.is_empty: continue
    lines = list(g.geoms) if isinstance(g, MultiLineString) else [g] if isinstance(g, LineString) else [l for l in getattr(g, "geoms", []) if isinstance(l, LineString)]
    segs = []
    for l in lines:
        if l.length < 0.4: continue
        s = np.array(l.simplify(0.06).segmentize(0.5).coords)
        if len(s) >= 2: segs.append(s)
    if segs:
        feats.append(dict(name=str(r.name) if isinstance(r.name, str) else "", kind="river", rank=int(r.scalerank), rings=segs, label=None))

# flatten: vertex list, per feature list of [start, end) ranges
LL, F = [], []
for f in feats:
    parts = []
    for ring in f["rings"]:
        a = len(LL); LL.extend(ring.tolist()); parts.append([a, len(LL)])
    lab = None
    if f["label"]:
        lab = len(LL); LL.append(list(f["label"]))
    F.append(dict(name=f["name"], kind=f["kind"], rank=f["rank"], parts=parts, lab=lab))
LL = np.array(LL)
G = np.array(D["geo"]["nodes"], float).reshape(-1, 2)
Gk = proj(LL[:, 0], LL[:, 1])

def folds(f):
    xs, ys = np.meshgrid(np.linspace(-4300, 3600, 80), np.linspace(-2600, 2300, 60))
    Q = np.c_[xs.ravel(), ys.ravel()]; h = 20.0
    J = (f(Q+[h,0])-f(Q-[h,0]))[:,0]*(f(Q+[0,h])-f(Q-[0,h]))[:,1] - (f(Q+[h,0])-f(Q-[h,0]))[:,1]*(f(Q+[0,h])-f(Q-[0,h]))[:,0]
    return float((J <= 0).mean())
warped = {}
for k, S in D["seasons"].items():
    Y = np.array(S["nodes"], float).reshape(-1, 2); best = None
    for sm in (1e3, 3e3, 1e4, 3e4, 1e5, 3e5, 1e6, 3e6, 1e7, 3e7):
        f = RBFInterpolator(G, Y, kernel="thin_plate_spline", smoothing=sm); fr = folds(f)
        if best is None or fr < best[1] - 1e-9: best = (sm, fr, f)
        if fr < 0.005: break
    warped[k] = np.round(best[2](Gk)).astype(int).ravel().tolist()
    print(k, "smoothing", best[0])
out = dict(source="Natural Earth 10m geography regions and rivers (public domain), clipped to within about 650 km of a place",
           feats=F, ll=np.round(LL, 2).ravel().tolist(), geo=np.round(Gk).astype(int).ravel().tolist(), seasons=warped)
json.dump(out, open(R / "docs/terrain.json", "w"), separators=(",", ":"))
kinds = {}
for f in F: kinds[f["kind"]] = kinds.get(f["kind"], 0) + 1
print("features", kinds, "vertices", len(LL), "size", round((R / "docs/terrain.json").stat().st_size / 1e3), "kB")
print(sorted({f["name"] for f in F if f["kind"] != "river"}))
