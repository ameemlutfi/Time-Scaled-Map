"""
Winter (north-east) and summer (south-west) monsoon travel times and time maps, model v2.

Season = departures every 7 days: winter 1 Nov to 28 Feb, summer 1 Jun to 30 Sep.
For each season: mean directed travel time, mean waiting, best and worst departure.
MDS per season on the symmetrised mean, with one common scale (set by fitting the
mean of the two seasons onto geography) so the slower season draws larger.
Coastline and graticule are rubber-sheeted onto each fit (thin-plate spline).

Writes out/seasons/*.csv, *.npy, summary.csv, and site/data.json for the page.
"""
import json, math
from pathlib import Path
import numpy as np, pandas as pd, geopandas as gpd
from shapely.geometry import box, MultiPolygon, LineString
from scipy.interpolate import RBFInterpolator
import build_model as bm

R = Path(__file__).resolve().parents[1]; OUT = R/"out"/"seasons"; OUT.mkdir(parents=True, exist_ok=True)
SITE = R/"docs"
P = bm.load_params(); M = bm.Model(P)
ids = M.ids; N = M.N; nodes = M.nodes
def days(m0, d0, m1, d1):
    a, b = bm.doy(m0, d0), bm.doy(m1, d1)
    span = (b - a) % 365
    return [(a + k) % 365 for k in range(0, span + 1, 7)]
SEASONS = {"winter": dict(label="Winter monsoon", sub="north-east, departures 1 Nov to 28 Feb", days=days(11, 1, 2, 28)),
           "summer": dict(label="Summer monsoon", sub="south-west, departures 1 Jun to 30 Sep", days=days(6, 1, 9, 30))}
res = {}
for k, S in SEASONS.items():
    T, Wt = M.matrices(S["days"])
    res[k] = dict(T=T, W=Wt, mean=T.mean(0), wmean=Wt.mean(0), tmin=T.min(0), tmax=T.max(0))
    np.save(OUT/f"tt_{k}_all_departures.npy", T)
    for nm in ("mean", "wmean", "tmin", "tmax"):
        pd.DataFrame(res[k][nm].round(1), index=ids, columns=ids).to_csv(OUT/f"{nm}_{k}.csv")
    print(k, len(S["days"]), "departures; median journey", round(float(np.median(res[k]["mean"][np.triu_indices(N,1)])), 1))

# ---------------------------------------------------------------- MDS
LON0, LAT0, RE = 72.0, 15.0, 6371.0
def proj(lon, lat): return np.c_[RE*np.radians(np.asarray(lon)-LON0)*np.cos(np.radians(LAT0)), RE*np.radians(np.asarray(lat)-LAT0)]
G = proj(nodes.lon.values, nodes.lat.values)
iu = np.triu_indices(N, 1)
def smacof(D, X0, iters=3000, tol=1e-10):
    X = X0.copy(); n = len(D)
    def stress(X):
        d = np.sqrt(((X[:,None]-X[None])**2).sum(-1)); return ((D[iu]-d[iu])**2).sum()
    s_old = stress(X)
    for _ in range(iters):
        d = np.sqrt(((X[:,None]-X[None])**2).sum(-1)); np.fill_diagonal(d, 1)
        B = -D/d; np.fill_diagonal(B, 0); np.fill_diagonal(B, -B.sum(1))
        X = B @ X / n; s = stress(X)
        if s_old - s < tol*s_old: break
        s_old = s
    return X
def stress1(D, X):
    d = np.sqrt(((X[:,None]-X[None])**2).sum(-1))
    return float(np.sqrt(((D[iu]-d[iu])**2).sum()/(D[iu]**2).sum())), d
def fit(D, seed=0, starts=8):
    rng = np.random.default_rng(seed)
    sc = np.median(D[iu]) / np.median(np.sqrt(((G[:,None]-G[None])**2).sum(-1))[iu]); best = None
    for k in range(starts):
        X0 = G*sc + (0 if k == 0 else rng.normal(0, D.mean()*0.3, G.shape))
        X = smacof(D, X0 - X0.mean(0)); s1, d = stress1(D, X)
        if best is None or s1 < best[0]: best = (s1, X, d)
    return best
def procrustes(A, B, scale=True):
    ma, mb = A.mean(0), B.mean(0); A0, B0 = A-ma, B-mb
    U, s, Vt = np.linalg.svd(A0.T @ B0); dfix = np.diag([1, np.sign(np.linalg.det(U @ Vt))]); Rm = U @ dfix @ Vt
    c = (s*np.diag(dfix)).sum()/(A0**2).sum() if scale else 1.0
    return c, Rm, mb - c*ma @ Rm
Dsym = {k: (r["mean"] + r["mean"].T)/2 for k, r in res.items()}
Dref = (Dsym["winter"] + Dsym["summer"]) / 2
s_ref, Xref, _ = fit(Dref)
c, Rr, tr = procrustes(Xref, G)
Yref = c*Xref @ Rr + tr
fits, summ = {}, []
for j, (k, D) in enumerate(Dsym.items()):
    s1, X, d = fit(D, seed=j+1)
    _, Rk, _ = procrustes(X, Xref, scale=False)
    Xr = X @ Rk
    Y = c*Xr @ Rr + (Yref.mean(0) - c*Xr.mean(0) @ Rr)
    resid = D - d; np.fill_diagonal(resid, 0)
    loc = np.sqrt((resid**2).sum(1)/(D**2).sum(1))
    asym = float(np.abs(res[k]["mean"] - res[k]["mean"].T)[iu].mean())
    fits[k] = dict(Y=Y, loc=loc, resid=resid, d=d)
    summ.append(dict(season=k, stress1=round(s1, 4), km_per_day=round(c, 2), median_journey_days=round(float(np.median(D[iu])), 1),
                     mean_out_back_gap_days=round(asym, 1), departures=len(SEASONS[k]["days"])))
    out = nodes[["id","name","lat","lon"]].copy()
    out["x_map_km"], out["y_map_km"] = Y[:,0].round(1), Y[:,1].round(1)
    out["displacement_km"] = np.hypot(*(Y-G).T).round(0); out["local_stress"] = loc.round(3)
    out.to_csv(OUT/f"coords_{k}.csv", index=False)
summ = pd.DataFrame(summ); summ.to_csv(OUT/"summary.csv", index=False); print(summ.to_string(index=False))

# ---------------------------------------------------------------- coast and graticule
BOX = (30, -8, 106, 36)
land = gpd.read_file(__import__("os").environ.get("NE_LAND_50M", str(R / "data" / "ne_50m_land.geojson"))).clip(box(*BOX))
rings = []
for g in land.geometry:
    for p in (g.geoms if isinstance(g, MultiPolygon) else [g]):
        if p.area < 0.15: continue
        ring = np.array(LineString(p.simplify(0.12).exterior.coords).segmentize(0.4).coords)
        onb = (np.abs(ring[:,0]-BOX[0])<1e-6)|(np.abs(ring[:,0]-BOX[2])<1e-6)|(np.abs(ring[:,1]-BOX[1])<1e-6)|(np.abs(ring[:,1]-BOX[3])<1e-6)
        run = []
        for pt, b in zip(ring, onb):
            if b:
                if len(run) > 1: rings.append(np.array(run))
                run = []
            else: run.append(pt)
        if len(run) > 1: rings.append(np.array(run))
grat = [np.c_[np.full(89, lon), np.linspace(-8, 36, 89)] for lon in range(30, 107, 5)] + \
       [np.c_[np.linspace(30, 106, 153), np.full(153, lat)] for lat in range(-5, 36, 5)]
flat = lambda L: (np.vstack(L), np.cumsum([0]+[len(l) for l in L]).tolist())
LR, LO = flat(rings); GR, GO = flat(grat)
LRk, GRk = proj(LR[:,0], LR[:,1]), proj(GR[:,0], GR[:,1])
def folds(f):
    xs, ys = np.meshgrid(np.linspace(-4300, 3600, 80), np.linspace(-2600, 2300, 60))
    Q = np.c_[xs.ravel(), ys.ravel()]; h = 20.0
    J = (f(Q+[h,0])-f(Q-[h,0]))[:,0]*(f(Q+[0,h])-f(Q-[0,h]))[:,1] - (f(Q+[h,0])-f(Q-[h,0]))[:,1]*(f(Q+[0,h])-f(Q-[0,h]))[:,0]
    return float((J <= 0).mean())
for k, F in fits.items():
    best = None
    for sm in (1e3, 3e3, 1e4, 3e4, 1e5, 3e5, 1e6, 3e6, 1e7, 3e7):
        f = RBFInterpolator(G, F["Y"], kernel="thin_plate_spline", smoothing=sm); fr = folds(f)
        if best is None or fr < best[1] - 1e-9: best = (sm, fr, f)
        if fr < 0.005: break
    F["tear"] = folds(RBFInterpolator(G, F["Y"], kernel="thin_plate_spline", smoothing=1e3))
    F["land"], F["grat"] = best[2](LRk), best[2](GRk)
    print(k, "smoothing", best[0], "folded", round(best[1], 4), "tear", round(F["tear"], 3))
# distance from each coast vertex to the nearest place, for the perspective view
nd = bm.hav(LR[:,1][:,None], LR[:,0][:,None], nodes.lat.values[None,:], nodes.lon.values[None,:]).min(1)

# ---------------------------------------------------------------- pair tables for the page
def worst(k, n=8):
    F = fits[k]; D = Dsym[k]; rr = F["resid"][iu]
    o = np.argsort(rr); a, b = np.array(ids)[iu[0]], np.array(ids)[iu[1]]
    nm = dict(zip(nodes.id, nodes.name))
    close = [[nm[a[i]], nm[b[i]], round(float(D[iu][i]), 1), round(float(F["d"][iu][i]), 1)] for i in o[::-1][:n]]
    far = [[nm[a[i]], nm[b[i]], round(float(D[iu][i]), 1), round(float(F["d"][iu][i]), 1)] for i in o[:n]]
    return close, far
r1 = lambda a: np.round(a, 1).ravel().tolist()
ri = lambda a: np.round(a).astype(int).ravel().tolist()
data = dict(ids=ids, names=nodes.name.tolist(), lat=nodes.lat.round(3).tolist(), lon=nodes.lon.round(3).tolist(),
            kind=nodes.kind.tolist(), kmday=round(c, 2), rings=LO, grat=GO,
            coast_ll=np.round(LR, 2).ravel().tolist(), coast_near_km=ri(nd),
            geo=dict(land=ri(LRk), grat=ri(GRk), nodes=ri(G)), seasons={})
for k, F in fits.items():
    r = res[k]; close, far = worst(k); sm = summ.set_index("season").loc[k]
    data["seasons"][k] = dict(label=SEASONS[k]["label"], sub=SEASONS[k]["sub"], stress=float(sm.stress1), median=float(sm.median_journey_days),
        asym=float(sm.mean_out_back_gap_days), tear=round(F["tear"], 3),
        nodes=ri(F["Y"]), land=ri(F["land"]), grat=ri(F["grat"]), ls=np.round(F["loc"], 3).tolist(),
        disp=ri(np.hypot(*(F["Y"]-G).T)), tt=r1(r["mean"]), wt=r1(r["wmean"]), tmin=r1(r["tmin"]), tmax=r1(r["tmax"]),
        close=close, far=far)
json.dump(data, open(SITE/"data.json", "w"), separators=(",", ":"))
print("data.json", round((SITE/"data.json").stat().st_size/1e6, 2), "MB")
