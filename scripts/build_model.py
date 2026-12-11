"""
Seasonal travel-time model: Arabian Sea and Bay of Bengal, c. 1600-1650.  Version 2.

Reads  data/nodes.csv, data/land_edges.csv, data/chains.csv, data/sea_edges.csv,
       data/params.json (all rates, windows, closures and traveller profiles)
Writes data/edges_directed.csv, data/sailing_rules.csv, data/speed_params.csv
       out/tt_month_MM.csv  (directed travel days, departure on the 15th)
       out/wait_month_MM.csv (days spent waiting for a season / port opening)
       out/tt_annual_mean.csv, out/tt_sym_month_MM.csv, out/geo_km.csv
       out/calibration.csv

Logic
- Sea legs: distance routed over a 0.1 deg ocean grid (Natural Earth 10m land),
  divided by a speed class, plus handling days and port access days.
  A leg may only depart inside a seasonal window and may not depart from a port
  closed to departures or arrive at a port closed to arrivals.  Otherwise the
  traveller waits.  Waiting is the seasonal signal.
- Land legs: attested chain times allocated by distance, otherwise
  road_km / rate.  Monsoon rains slow South Asian roads Jun 15 - Sep 30.
  A traveller profile multiplies land legs (merchant = 1).
- Earliest-arrival (time-dependent Dijkstra) from every node, for a departure
  on the 15th of each month.  Model.route() returns the legs of one journey with
  its time split into components, for calibration.

Usage: python build_model.py [--profile merchant]
"""
import json, heapq, math, os, sys, copy
from pathlib import Path
import numpy as np, pandas as pd

ROOT = Path(__file__).resolve().parents[1]
D, O = ROOT / "data", ROOT / "out"
LAND_GEOJSON = Path(os.environ.get("NE_LAND", ROOT / "data" / "ne_10m_land.geojson"))
MONTHS = ["Jan","Feb","Mar","Apr","May","Jun","Jul","Aug","Sep","Oct","Nov","Dec"]
H = 365 * 3

def doy(m, d):  # day of year, 0-based, non-leap
    return sum([31,28,31,30,31,30,31,31,30,31,30,31][:m-1]) + d - 1

def hav(lat1, lon1, lat2, lon2):
    p = np.radians
    a = np.sin(p(lat2-lat1)/2)**2 + np.cos(p(lat1))*np.cos(p(lat2))*np.sin(p(lon2-lon1)/2)**2
    return 6371.0 * 2 * np.arcsin(np.sqrt(a))

def in_win(d, a, b):
    d %= 365
    return a <= d <= b if a <= b else (d >= a or d <= b)

def ddmm(a):
    return f"{pd.Timestamp(2001,1,1)+pd.Timedelta(days=a):%d %b}"

# ------------------------------------------------------------- parameters
def load_params(path=None):
    path = Path(path) if path else D / "params.json"
    P = json.load(open(path))
    return P

GROUP = {"SI":"WIND","GJ":"WIND","KK":"WIND","ML":"WIND","CY":"CEY","CO":"COR",
         "BE":"BEN","BU":"EAST","ST":"EAST","PG":"GULF","OM":"GULF","SA":"ARAB",
         "RS":"RED","HA":"AFR"}
W = {"WIND","GULF","ARAB","RED","AFR"}
E = {"COR","BEN","EAST"}

def rule_id(gf, gt, kind):
    if gf == gt:
        return "R13c same coast" if kind == "coastal" else "R13 same coast"
    if kind == "coastal" and {gf,gt} in ({"ARAB","AFR"},{"RED","AFR"},{"CEY","WIND"},{"CEY","COR"}):
        return "R12 short coastal"
    if {gf,gt} in ({"CEY","WIND"},{"CEY","COR"}): return "R12 around Comorin"
    if gf in ("WIND","CEY") and gt == "GULF": return "R01 India to Gulf"
    if gf == "GULF" and gt in ("WIND","CEY"): return "R02 Gulf to India"
    if gf in ("WIND","CEY") and gt in ("ARAB","RED"): return "R03 India to Red Sea/Aden"
    if gf in ("ARAB","RED") and gt in ("WIND","CEY"): return "R04 Red Sea/Aden to India"
    if gf == "GULF" and gt in ("ARAB","RED"): return "R05a Gulf to Arabia"
    if gf in ("ARAB","RED") and gt == "GULF": return "R05b Arabia to Gulf"
    if gt == "AFR" and gf in ("WIND","GULF","CEY"): return "R06a India/Gulf to East Africa"
    if gf == "AFR" and gt in ("WIND","GULF","CEY"): return "R06b East Africa to India/Gulf"
    if gf in ("ARAB","RED") and gt == "AFR": return "R06c Arabia to East Africa"
    if gf == "AFR" and gt in ("ARAB","RED"): return "R06d East Africa to Arabia"
    if gf == "ARAB" and gt == "RED": return "R15a into the Red Sea"
    if gf == "RED" and gt == "ARAB": return "R15b out of the Red Sea"
    if gf in W and gt in E: return "R07 west to Bay/Straits"
    if gf in E and gt in W: return "R08 Bay/Straits to west"
    if gf in ("COR","BEN","CEY") and gt == "EAST": return "R09 Bay west to east"
    if gf == "EAST" and gt in ("COR","BEN","CEY"): return "R10 Bay east to west"
    if gf == "BEN" and gt in ("COR","CEY"): return "R11a Bengal to Coromandel"
    if gf in ("COR","CEY") and gt == "BEN": return "R11b Coromandel to Bengal"
    raise ValueError((gf, gt, kind))

def windows(P, rid):
    return [(doy(a,b), doy(c,d), sp) for a,b,c,d,sp in P["rules"][rid]["windows"]]

def closure_days(P, zone, which):
    return [(doy(a,b), doy(c,d)) for a,b,c,d in P["closures"].get(zone, {}).get(which, [])]

# ------------------------------------------------------------- sea distances
def sea_distances(nodes, pairs, cache_path=D/"sea_km.json", paths_path=D/"sea_paths.json"):
    """Routed km for each 'A-B' pair, cached. Computes missing pairs on the ocean grid."""
    cache = json.load(open(cache_path)) if cache_path.exists() else {}
    paths = json.load(open(paths_path)) if paths_path.exists() else {}
    missing = [p for p in pairs if p not in cache or p not in paths]
    if missing:
        import geopandas as gpd
        from shapely import contains_xy
        from shapely.ops import unary_union
        from skimage.graph import MCP_Geometric
        from scipy import ndimage
        RES, LON0, LON1, LAT0, LAT1 = 0.1, 30.0, 106.0, -8.0, 33.0
        lons = np.arange(LON0, LON1, RES) + RES/2
        lats = np.arange(LAT1, LAT0, -RES) - RES/2
        LON, LAT = np.meshgrid(lons, lats)
        land = gpd.read_file(LAND_GEOJSON).cx[LON0-1:LON1+1, LAT0-1:LAT1+1]
        is_land = contains_xy(unary_union(land.geometry.values), LON, LAT)
        # Adam's Bridge / Palk Strait: too shallow for ocean-going ships
        is_land |= (LON > 79.05) & (LON < 79.95) & (LAT > 8.85) & (LAT < 9.45)
        lab, _ = ndimage.label(~is_land, structure=np.ones((3,3)))
        is_land |= (lab != lab[int((LAT1-10)/RES), int((65-LON0)/RES)])
        cost = np.where(is_land, np.inf, 1.0)
        ocean_rc = np.argwhere(~is_land)
        nd = nodes.set_index("id")
        def snap(n):
            lat, lon = nd.lat[n], nd.lon[n]
            d = (lats[ocean_rc[:,0]] - lat)**2 + ((lons[ocean_rc[:,1]] - lon) * math.cos(math.radians(lat)))**2
            r, c = ocean_rc[d.argmin()]
            return int(r), int(c)
        mcp = {}
        for p in missing:
            a, b = p.split("-")
            if a not in mcp:
                m = MCP_Geometric(cost, fully_connected=True); m.find_costs([snap(a)]); mcp[a] = m
            path = np.array(mcp[a].traceback(snap(b)))
            pl, pn = lats[path[:,0]], lons[path[:,1]]
            cache[p] = round(float(hav(pl[:-1], pn[:-1], pl[1:], pn[1:]).sum()), 1)
            paths[p] = [[round(float(lons[c]),2), round(float(lats[r]),2)] for r, c in path[::4]]
        json.dump(cache, open(cache_path, "w"), indent=0)
        json.dump(paths, open(paths_path, "w"))
    return cache

# ------------------------------------------------------------- the model
class Model:
    def __init__(self, P, profile="merchant", data_dir=None):
        self.P, self.profile = P, profile
        self.D = Path(data_dir) if data_dir else D
        self.prof = P["profiles"][profile]["land"]
        nodes = pd.read_csv(self.D/"nodes.csv")
        nodes["port_access_days"] = nodes["port_access_days"].fillna(0)
        self.nodes = nodes
        self.ids = list(nodes.id)
        self.idx = {k: i for i, k in enumerate(self.ids)}
        self.N = len(nodes)
        self.geo = hav(nodes.lat.values[:,None], nodes.lon.values[:,None], nodes.lat.values[None,:], nodes.lon.values[None,:])
        self._sea(); self._land(); self._edges()

    def gkm(self, a, b): return float(self.geo[self.idx[a], self.idx[b]])
    def zone(self, n): return self.nodes.zone[self.idx[n]]

    def closed(self, zone, d, which):
        return any(in_win(d, a, b) for a, b in closure_days(self.P, zone, which))

    def _sea(self):
        se = pd.read_csv(self.D/"sea_edges.csv")
        km = sea_distances(self.nodes, [f"{r.a}-{r.b}" for r in se.itertuples()], self.D/"sea_km.json", self.D/"sea_paths.json")
        self.sea_rows = []
        for r in se.itertuples():
            for f, t in ((r.a, r.b), (r.b, r.a)):
                zf, zt = self.zone(f), self.zone(t)
                rid = rule_id(GROUP[zf], GROUP[zt], r.kind)
                self.sea_rows.append(dict(src=f, dst=t, mode="sea_"+r.kind, km=km[f"{r.a}-{r.b}"], rule=rid,
                    windows=windows(self.P, rid), source_id=self.P["rules"][rid]["source"], zf=zf, zt=zt))

    def _land(self):
        P, gkm = self.P, self.gkm
        le = pd.read_csv(self.D/"land_edges.csv"); ch = pd.read_csv(self.D/"chains.csv").set_index("chain_id")
        att_river = {tuple(k.split("-")): v for k, v in P["attested_river"].items()}
        chain_alloc = {}
        for cid, c in ch.iterrows():
            legs = list(zip(c.route.split(">")[:-1], c.route.split(">")[1:]))
            if cid == "C01":   # Tavernier coss: Surat-Burhanpur 132, Burhanpur-Sironj 101, Sironj-Agra 106
                w = [132, 101, 106*gkm("SRJ","GWL")/(gkm("SRJ","GWL")+gkm("GWL","AGR")),
                     106*gkm("GWL","AGR")/(gkm("SRJ","GWL")+gkm("GWL","AGR"))]
            else:
                w = [gkm(a, b) for a, b in legs]
            for (a, b), wi in zip(legs, w):
                chain_alloc[frozenset((a, b))] = (c.days * wi / sum(w), c.source_id, cid)
        self.land_rows = []
        LAND, RIVER = P["land"], P["river"]
        for r in le.itertuples():
            pairs = [(r.a, r.b)] if r.directional == 1 else [(r.a, r.b), (r.b, r.a)]
            for f, t in pairs:
                km = gkm(f, t); src, note, chain = "MODEL", "", False
                if r.mode == "ferry":
                    days, rkm, kind = P["ferry_days"]["-".join(sorted((f, t)))], km, "ferry"
                elif r.mode == "river":
                    rkm, kind = km * 1.3, "river"
                    if (f, t) in att_river:
                        days, src = att_river[(f, t)]
                    elif (t, f) in att_river and r.terrain == "river_up":
                        days = att_river[(t, f)][0] * (RIVER["ganges_up_factor"] if f in ("RAJ","HUG","DHK","KSM") else 2.5)
                        src = att_river[(t, f)][1] + ";MODEL"
                    elif r.terrain == "river_down":
                        days = rkm / RIVER["indus_down"] if f in ("LHR","MUL","SEH","THA","BHK") else rkm / RIVER["ganges_down"]
                    elif r.terrain == "river_up":
                        days = rkm / (RIVER["indus_up"] if f in ("MUL","SEH","THA") else LAND["river_flat"][0] / RIVER["ganges_up_factor"])
                    else:
                        days = rkm / LAND["river_flat"][0]
                    days *= RIVER.get("scale", 1.0) if src == "MODEL" else 1.0
                else:
                    kind = "land"
                    rate, sin = LAND[r.terrain]
                    rkm = km * sin
                    key = frozenset((f, t))
                    if isinstance(r.chain_id, str) and key in chain_alloc:
                        days, src, cid = chain_alloc[key]; chain = True
                        days *= P.get("chain_scale", 1.0)
                        note = f"allocated from chain {cid}"
                    else:
                        days = rkm / rate
                self.land_rows.append(dict(src=f, dst=t, mode=r.mode, kind=kind, terrain=r.terrain, chain=chain,
                    km=round(rkm,1), base_days=round(days,3), source_id=src,
                    note=(note or (r.notes if isinstance(r.notes,str) else ""))))

    def monsoon_region(self, n):
        la, lo = self.nodes.lat[self.idx[n]], self.nodes.lon[self.idx[n]]
        return 8 <= la <= 30.5 and 68 <= lo <= 93

    def land_mult(self, f, t, terrain, d):
        """returns (multiplier, monsoon_applied, winter_applied)"""
        P = self.P; d %= 365
        for a, b, m1, d1, m2, d2 in P["seasonal_closures_land"]:
            if {f, t} == {a, b} and in_win(d, doy(m1,d1), doy(m2,d2)):
                return math.inf, False, False
        m, mon, win = 1.0, False, False
        mm = P["monsoon"]
        if terrain not in ("desert",) and self.monsoon_region(f) and self.monsoon_region(t) and in_win(d, doy(*mm["start"]), doy(*mm["end"])):
            m *= mm["penalty"]; mon = True
        for a, b in P["winter_slow_pairs"]:
            if {f, t} == {a, b} and in_win(d, doy(12,1), doy(2,28)):
                m *= P["winter_penalty"]; win = True
        return m, mon, win

    def _finalize(self, raw, mov):
        A = np.full(365, np.inf); Dp = np.full(365, np.inf); Mv = np.full(365, np.inf)
        best, bestd, bestm = np.inf, np.inf, np.inf
        for d in range(H-1, -1, -1):
            if raw[d] < best: best, bestd, bestm = raw[d], d, mov[d]
            if d < 365: A[d], Dp[d], Mv[d] = best - d, bestd - d, bestm
        return A, Dp, Mv

    def through(self): return bool(self.P.get("through_sailing", False))

    def acc(self, i):
        """port access days at node index i (lighterage, river approach), scaled"""
        return float(self.nodes.port_access_days[i]) * self.P["access_scale"]

    def sea_leg(self, r, d):
        """duration and speed class for a sea leg departing on day d, or (inf, None).
        With through_sailing the duration is sailing only; handling and port access are
        charged when boarding and leaving the ship (see td_dijkstra)."""
        P = self.P
        if self.closed(r["zf"], d, "dep"): return math.inf, None
        extra = 0.0 if self.through() else P["handling_days"] + self.acc(self.idx[r["src"]]) + self.acc(self.idx[r["dst"]])
        best, bsp = math.inf, None
        for a, b, sp in r["windows"]:
            if in_win(d, a, b):
                sp2 = "coastal" if r["mode"] == "sea_coastal" else sp
                dur = r["km"] / P["sea_speed"][sp2] + extra
                if not self.closed(r["zt"], d + dur, "arr") and dur < best:
                    best, bsp = dur, sp2
        return best, bsp

    def _edges(self):
        self.edges = []
        for r in self.sea_rows:
            raw = np.full(H, np.inf); mov = np.full(H, np.inf)
            for d in range(H):
                dur, _ = self.sea_leg(r, d)
                if math.isfinite(dur): raw[d], mov[d] = d + dur, dur
            A, Dp, Mv = self._finalize(raw, mov)
            r["base_days_fair"] = round(r["km"]/self.P["sea_speed"]["coastal" if r["mode"]=="sea_coastal" else "fair"]
                + self.P["handling_days"] + self.P["access_scale"]*(self.nodes.port_access_days[self.idx[r["src"]]] + self.nodes.port_access_days[self.idx[r["dst"]]]), 1)
            self.edges.append((self.idx[r["src"]], self.idx[r["dst"]], A, Dp, Mv, ("sea", r)))
        for r in self.land_rows:
            raw = np.full(H, np.inf); mov = np.full(H, np.inf)
            pm = self.prof if r["kind"] == "land" else 1.0
            seasonal = r["kind"] == "land" or self.P.get("monsoon_applies_to_rivers", True)
            for d in range(H):
                m, _, _ = self.land_mult(r["src"], r["dst"], r["terrain"], d) if seasonal else (1.0, False, False)
                if math.isfinite(m):
                    raw[d], mov[d] = d + r["base_days"]*m*pm, r["base_days"]*m*pm
            A, Dp, Mv = self._finalize(raw, mov)
            self.edges.append((self.idx[r["src"]], self.idx[r["dst"]], A, Dp, Mv, (r["kind"], r)))
        self.adj = [[] for _ in range(self.N)]
        for e in self.edges: self.adj[e[0]].append(e)

    def td_dijkstra(self, s, t0, track=False, kinds=None):
        """Earliest arrival from node s leaving on day t0. States: v (ashore) and N+v (aboard at v).
        Boarding costs handling plus port access at the port of embarkation; leaving the ship
        costs port access at the port of landing. A ship may sail on through a port without
        either charge. Without through_sailing these charges sit inside every sea leg (v1)."""
        N = self.N; S = 2 * N
        T = np.full(S, np.inf); Wt = np.full(S, np.inf); T[s] = 0.0; Wt[s] = 0.0
        pred = [None]*S
        pq = [(0.0, s)]; done = np.zeros(S, bool)
        thr = self.through(); hd = self.P["handling_days"]
        while pq:
            tt, st = heapq.heappop(pq)
            if done[st]: continue
            done[st] = True
            u, aboard = st % N, st >= N
            for e in self.adj[u]:
                _, v, A, Dp, Mv, (kind, _r) = e
                if kinds is not None and kind not in kinds: continue
                if kind == "sea":
                    # boarding: handling and port access are spent after the ship sails, as in v1,
                    # so a sailing date in a source keeps its meaning at the edge of a window
                    pre, post = 0.0, ((hd + self.acc(u)) if (thr and not aboard) else 0.0)
                    nst = N + v
                else:
                    pre, post = (self.acc(u) if (thr and aboard) else 0.0), 0.0
                    nst = v
                delay = pre + post
                now = t0 + tt + pre
                k = int(math.ceil(now - 1e-9)); slack = k - now
                a = A[k % 365]
                if thr and aboard and kind == "sea":
                    # a ship sailing on past a port does not wait for the next day: if the leg
                    # may start on the current day, it starts now (v2 fix, December 2026)
                    kf = int(math.floor(now + 1e-9))
                    if math.isfinite(A[kf % 365]) and Dp[kf % 365] == 0 and (now - kf) > 1e-9:
                        k, slack, a = kf, 0.0, Mv[kf % 365]
                if not math.isfinite(a): continue
                cand = tt + delay + slack + a
                if cand < T[nst] - 1e-9:
                    T[nst] = cand
                    Wt[nst] = max(0.0, Wt[st] + slack + (a - Mv[k % 365]))
                    if track: pred[nst] = (st, e, k, slack, delay)
                    heapq.heappush(pq, (cand, nst))
        Tland, Tsea = T[:N], T[N:] + (np.array([self.acc(i) for i in range(N)]) if thr else 0.0)
        use_sea = Tsea < Tland
        Tout = np.where(use_sea, Tsea, Tland); Wout = np.where(use_sea, Wt[N:], Wt[:N])
        Tout[s] = 0.0; Wout[s] = 0.0
        if track: return Tout, Wout, (pred, use_sea)
        return Tout, Wout

    def route(self, s, t, t0, kinds=None):
        """legs of the earliest-arrival journey s -> t leaving on day t0, with components.
        Sea legs carry board (bool), handling and acc_raw (unscaled access days charged on
        boarding and on landing), so total = sum(wait + move) over legs."""
        T, Wt, (pred, use_sea) = self.td_dijkstra(self.idx[s], t0, track=True, kinds=kinds)
        j0 = self.idx[t]
        if not math.isfinite(T[j0]): return None
        N, thr = self.N, self.through()
        st = N + j0 if use_sea[j0] else j0
        raw = []
        while pred[st] is not None:
            pst, e, k, slack, delay = pred[st]
            raw.append((pst, st, e, k, slack, delay)); st = pst
        raw.reverse()
        legs = []
        for n_, (pst, st, e, k, slack, delay) in enumerate(raw):
            _, v, A, Dp, Mv, (kind, r) = e
            u = pst % N
            dep = k + int(Dp[k % 365])
            leg = dict(src=self.ids[u], dst=self.ids[v], kind=kind, wait=slack + float(Dp[k % 365]),
                       move=float(Mv[k % 365]), dep_day=dep % 365)
            if kind == "sea":
                dur, sp = self.sea_leg(r, dep)
                board = thr and pst < N
                acc_raw = 0.0
                if not thr:
                    acc_raw = float(self.nodes.port_access_days[u] + self.nodes.port_access_days[v])
                else:
                    if board: acc_raw += float(self.nodes.port_access_days[u])
                    nxt_land = (n_ + 1 < len(raw) and raw[n_ + 1][1] < N) or (n_ + 1 == len(raw))
                    if nxt_land: acc_raw += float(self.nodes.port_access_days[v])
                leg.update(km=r["km"], speed=sp, coastal=r["mode"]=="sea_coastal", acc_raw=acc_raw, rule=r["rule"],
                           board=bool(board) if thr else True)
                leg["move"] += delay if board else 0.0   # boarding handling and access
            else:
                if kind == "land":
                    m, mon, win = self.land_mult(r["src"], r["dst"], r["terrain"], dep)
                    leg.update(terrain=r["terrain"], chain=r["chain"], base=r["base_days"], monsoon=mon,
                               winter=self.P["winter_penalty"] if win else 1.0)
                else:
                    m, mon, _ = self.land_mult(r["src"], r["dst"], r["terrain"], dep) if self.P.get("monsoon_applies_to_rivers", True) else (1.0, False, False)
                    leg.update(base=r["base_days"], terrain=r["terrain"], monsoon=mon, src_id=r["source_id"])
                if delay and legs: legs[-1]["move"] += delay       # landing access belongs to the sea leg
            legs.append(leg)
        if thr and use_sea[j0] and legs: legs[-1]["move"] += self.acc(j0)
        return dict(total=float(T[j0]), wait=float(Wt[j0]), legs=legs)

    def matrices(self, days=None):
        days = days or [doy(m+1, 15) for m in range(12)]
        allT = np.zeros((len(days), self.N, self.N)); allW = np.zeros_like(allT)
        for m, t0 in enumerate(days):
            for s in range(self.N):
                allT[m, s], allW[m, s] = self.td_dijkstra(s, t0)
        return allT, allW

# ------------------------------------------------------------- outputs
def write_outputs(M, allT, allW):
    ids, P = M.ids, M.P
    O.mkdir(exist_ok=True)
    for m in range(12):
        pd.DataFrame(allT[m].round(1), index=ids, columns=ids).to_csv(O/f"tt_month_{m+1:02d}_{MONTHS[m]}.csv")
        pd.DataFrame(allW[m].round(1), index=ids, columns=ids).to_csv(O/f"wait_month_{m+1:02d}_{MONTHS[m]}.csv")
        sym = (allT[m] + allT[m].T) / 2
        pd.DataFrame(sym.round(1), index=ids, columns=ids).to_csv(O/f"tt_sym_month_{m+1:02d}_{MONTHS[m]}.csv")
    pd.DataFrame(allT.mean(0).round(1), index=ids, columns=ids).to_csv(O/"tt_annual_mean.csv")
    pd.DataFrame(M.geo.round(0), index=ids, columns=ids).to_csv(O/"geo_km.csv")
    np.save(O/"tt_all_months.npy", allT); np.save(O/"wait_all_months.npy", allW)

    fmt = lambda w: "; ".join(f"{ddmm(a)}-{ddmm(b)} ({sp})" for a,b,sp in w)
    er = [dict(src=r["src"], dst=r["dst"], mode=r["mode"], km=r["km"], base_days=r["base_days_fair"],
               season_rule=r["rule"], departure_windows=fmt(r["windows"]), source_id=r["source_id"], note="") for r in M.sea_rows]
    mp = P["monsoon"]["penalty"]
    er += [dict(src=r["src"], dst=r["dst"], mode=r["mode"]+("/"+r["terrain"] if r["mode"]!="ferry" else ""), km=r["km"],
                base_days=round(r["base_days"],2),
                season_rule=f"monsoon x{mp:g} Jun15-Sep30 (S Asia)" if (r["kind"]=="land" and M.monsoon_region(r["src"]) and M.monsoon_region(r["dst"]) and r["terrain"]!="desert") else "",
                departure_windows="", source_id=r["source_id"], note=r["note"]) for r in M.land_rows]
    pd.DataFrame(er).to_csv(D/"edges_directed.csv", index=False)

    rows = [dict(rule=k, departure_windows=fmt(windows(P, k)), source_id=v["source"], note=v.get("note",""))
            for k, v in sorted(P["rules"].items())]
    for z, c in P["closures"].items():
        for which, lab in (("dep", "no departures"), ("arr", "no arrivals")):
            w = closure_days(P, z, which)
            if w: rows.append(dict(rule=f"Port closure {z} ({lab})", departure_windows="; ".join(f"{ddmm(a)}-{ddmm(b)}" for a,b in w),
                                   source_id=c["source"], note=c.get("note","")))
    pd.DataFrame(rows).to_csv(D/"sailing_rules.csv", index=False)

    ps = P["param_sources"]
    sp = [dict(parameter=f"sea speed {k}", value=round(v,1), unit="km/day", source_id=ps.get(f"sea_speed.{k}", "")) for k, v in P["sea_speed"].items()]
    sp += [dict(parameter="sea handling per leg", value=round(P["handling_days"],2), unit="days", source_id=ps.get("handling_days","")),
           dict(parameter="port access scale", value=round(P["access_scale"],2), unit="x port_access_days in Nodes", source_id=ps.get("access_scale",""))]
    sp += [dict(parameter=f"land {k} rate", value=round(v[0],1), unit="km/day", source_id=ps.get(f"land.{k}","")) for k, v in P["land"].items()]
    sp += [dict(parameter=f"land {k} sinuosity", value=v[1], unit="road km / straight km", source_id="MODEL") for k, v in P["land"].items()]
    sp += [dict(parameter=f"river {k}", value=round(v,2), unit="km/day" if k not in ("ganges_up_factor","scale") else "x", source_id=ps.get(f"river.{k}","")) for k, v in P["river"].items()]
    sp += [dict(parameter="chain scale", value=round(P.get("chain_scale",1.0),2), unit="x attested chain days", source_id=ps.get("chain_scale","")),
           dict(parameter="monsoon road penalty", value=round(P["monsoon"]["penalty"],2), unit="x, Jun 15-Sep 30, S Asia non-desert", source_id=ps.get("monsoon.penalty","")),
           dict(parameter="winter penalty Kandahar-Kabul-Peshawar", value=P["winter_penalty"], unit="x Dec-Feb", source_id="MODEL")]
    sp += [dict(parameter=f"profile {k}", value=round(v["land"],2), unit="x land leg time", source_id=v.get("source","")) for k, v in P["profiles"].items()]
    pd.DataFrame(sp).to_csv(D/"speed_params.csv", index=False)

def calibration(M):
    rows = []
    for a, b, (mo, dd), att, src, note in M.P["calibration_checks"]:
        if a not in M.idx or b not in M.idx: continue
        T, Wt = M.td_dijkstra(M.idx[a], doy(mo, dd))
        rows.append(dict(origin=a, destination=b, depart=ddmm(doy(mo, dd)), attested_days=att,
                         model_days=round(T[M.idx[b]],1), model_wait_days=round(Wt[M.idx[b]],1), source_id=src, note=note))
    df = pd.DataFrame(rows); df.to_csv(O/"calibration.csv", index=False)
    return df

if __name__ == "__main__":
    prof = sys.argv[sys.argv.index("--profile")+1] if "--profile" in sys.argv else "merchant"
    P = load_params()
    M = Model(P, prof)
    allT, allW = M.matrices()
    write_outputs(M, allT, allW)
    print(calibration(M).to_string())
    print("nodes", M.N, "sea edges", len(M.sea_rows), "land edges", len(M.land_rows))
