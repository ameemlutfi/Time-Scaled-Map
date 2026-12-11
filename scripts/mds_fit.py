"""
Best-fit time-space maps by metric MDS.

Input : out/tt_all_months.npy (12 x N x N directed days), data/nodes.csv
Output: out/mds/coords_{annual,MM}.csv   aligned map positions (km frame) + displacement
        out/mds/node_stress.csv            local stress and signed residual per node and month
        out/mds/pair_residuals_annual.csv  every pair: time, fitted map days, residual
        out/mds/summary.csv                stress-1, scale (km per day), asymmetry per fit

Method
1. Symmetrise: S = (T + T') / 2  (days).
2. Metric SMACOF (unweighted), initialised from the geographic layout scaled to days,
   best of several starts.  Kruskal stress-1 reported.
3. Similarity Procrustes of the annual fit onto projected geography (rotation, uniform scale,
   translation, no reflection).  The scale c (km per day) is then fixed, and each month is
   rotated and translated onto the annual frame with the same c, so a month that is slower
   overall really does draw larger.
"""
import numpy as np, pandas as pd
from pathlib import Path
R = Path(__file__).resolve().parents[1]; O = R/"out"; MO = O/"mds"; MO.mkdir(exist_ok=True)
M = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()
nodes = pd.read_csv(R/"data/nodes.csv"); ids = list(nodes.id); N = len(ids)
T = np.load(O/"tt_all_months.npy")
LON0, LAT0, RE = 72.0, 15.0, 6371.0
def proj(lon, lat):
    return np.c_[RE*np.radians(lon-LON0)*np.cos(np.radians(LAT0)), RE*np.radians(lat-LAT0)]
G = proj(nodes.lon.values, nodes.lat.values)

def smacof(D, X0, iters=3000, tol=1e-10):
    n = len(D); X = X0.copy()
    def stress(X):
        d = np.sqrt(((X[:,None]-X[None])**2).sum(-1)); iu = np.triu_indices(n,1)
        return ((D[iu]-d[iu])**2).sum()
    s_old = stress(X)
    for _ in range(iters):
        d = np.sqrt(((X[:,None]-X[None])**2).sum(-1)); np.fill_diagonal(d, 1)
        B = -D/d; np.fill_diagonal(B, 0); np.fill_diagonal(B, -B.sum(1))
        X = B @ X / n
        s = stress(X)
        if s_old - s < tol*s_old: break
        s_old = s
    return X, s

def stress1(D, X):
    d = np.sqrt(((X[:,None]-X[None])**2).sum(-1)); iu = np.triu_indices(len(D),1)
    return np.sqrt(((D[iu]-d[iu])**2).sum()/(D[iu]**2).sum()), d

def fit(D, seed=0, starts=8):
    rng = np.random.default_rng(seed)
    scale0 = np.median(D[np.triu_indices(N,1)]) / np.median(np.sqrt(((G[:,None]-G[None])**2).sum(-1))[np.triu_indices(N,1)])
    best = None
    for k in range(starts):
        X0 = G*scale0 + (0 if k == 0 else rng.normal(0, D.mean()*0.3, G.shape))
        X, _ = smacof(D, X0 - X0.mean(0))
        s1, d = stress1(D, X)
        if best is None or s1 < best[0]: best = (s1, X, d)
    return best

def procrustes(A, B, scale=True):
    """find c, Rm, t minimising |c A Rm + t - B|, proper rotation only"""
    ma, mb = A.mean(0), B.mean(0); A0, B0 = A-ma, B-mb
    U, s, Vt = np.linalg.svd(A0.T @ B0)
    dfix = np.diag([1, np.sign(np.linalg.det(U @ Vt))])
    Rm = U @ dfix @ Vt
    c = (s * np.diag(dfix)).sum() / (A0**2).sum() if scale else 1.0
    return c, Rm, mb - c * ma @ Rm

rows, nrows = [], []
def record(tag, D, X, s1, d, c, Rm, t, Tdir):
    Y = c * X @ Rm + t
    iu = np.triu_indices(N,1)
    asym = np.abs(Tdir - Tdir.T)[iu].mean()
    rows.append(dict(fit=tag, stress1=round(s1,4), km_per_day=round(c,2),
                     median_time_days=round(float(np.median(D[iu])),1), mean_asymmetry_days=round(float(asym),1)))
    res = D - d            # >0: journey takes longer than the map shows (map too close)
    np.fill_diagonal(res, 0)
    loc = np.sqrt((res**2).sum(1) / (D**2).sum(1))
    signed = res.sum(1) / (N-1)
    out = nodes[["id","name","lat","lon"]].copy()
    out["x_geo_km"], out["y_geo_km"] = G[:,0].round(1), G[:,1].round(1)
    out["x_map_km"], out["y_map_km"] = Y[:,0].round(1), Y[:,1].round(1)
    out["displacement_km"] = np.hypot(*(Y-G).T).round(0)
    out["local_stress"] = loc.round(3); out["mean_signed_residual_days"] = signed.round(1)
    out.to_csv(MO/f"coords_{tag}.csv", index=False)
    for i in range(N):
        nrows.append(dict(fit=tag, id=ids[i], local_stress=round(loc[i],3), mean_signed_residual_days=round(signed[i],1),
                          displacement_km=round(float(np.hypot(*(Y[i]-G[i]))),0)))
    return Y, res

# annual: mean of the 12 symmetrised months
Dm = [(T[m] + T[m].T)/2 for m in range(12)]
DA = np.mean(Dm, 0); TA = T.mean(0)
s1, XA, dA = fit(DA)
cA, RA, tA = procrustes(XA, G)
YA, resA = record("annual", DA, XA, s1, dA, cA, RA, tA, TA)
iu = np.triu_indices(N,1)
pd.DataFrame(dict(a=np.array(ids)[iu[0]], b=np.array(ids)[iu[1]], time_days=DA[iu].round(1),
                  map_days=dA[iu].round(1), residual_days=resA[iu].round(1),
                  geo_km=np.sqrt(((G[:,None]-G[None])**2).sum(-1))[iu].round(0))
             ).sort_values("residual_days").to_csv(MO/"pair_residuals_annual.csv", index=False)
print("annual stress-1", round(s1,3), "km/day", round(cA,1))

# monthly, aligned onto the annual map frame with the annual scale
for m in range(12):
    s1m, Xm, dm = fit(Dm[m], seed=m+1)
    _, Rm_, _ = procrustes(Xm, XA, scale=False)
    Xr = Xm @ Rm_
    # translate so the weighted centre matches the annual
    tm = (YA.mean(0) - cA * Xr.mean(0) @ RA)
    Y, _ = record(f"{m+1:02d}_{M[m]}", Dm[m], Xr, s1m, dm, cA, RA, tm, T[m])
    print(M[m], "stress-1", round(s1m,3))
pd.DataFrame(rows).to_csv(MO/"summary.csv", index=False)
pd.DataFrame(nrows).to_csv(MO/"node_stress.csv", index=False)
print(pd.DataFrame(rows).to_string())
