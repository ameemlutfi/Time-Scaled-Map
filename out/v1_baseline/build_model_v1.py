"""
Seasonal travel-time model: Arabian Sea and Bay of Bengal, c. 1600-1650.

Reads  data/nodes.csv, data/land_edges.csv, data/chains.csv
Writes data/edges_directed.csv, data/sailing_rules.csv, data/speed_params.csv
       out/tt_month_MM.csv  (directed travel days, departure on the 15th)
       out/wait_month_MM.csv (days spent waiting for a season / port opening)
       out/tt_annual_mean.csv, out/tt_sym_month_MM.csv, out/geo_km.csv
       out/calibration.csv

Logic
- Sea legs: distance routed over a 0.1 deg ocean grid (Natural Earth 10m land),
  divided by a speed class, plus 1 day handling and port access days.
  A leg may only depart inside a seasonal window (sailing_rules) and may not
  depart from or arrive into a closed port (port_closures).  If the window is
  shut the traveller waits.  Waiting is the seasonal signal.
- Land legs: attested chain times allocated by distance, otherwise
  road_km / rate.  Monsoon rains slow South Asian roads Jun 15 - Sep 30.
- Earliest-arrival (time-dependent Dijkstra) from every node, for a departure
  on the 15th of each month.
"""
import json, heapq, math, os
from pathlib import Path
import numpy as np, pandas as pd, geopandas as gpd
from shapely import contains_xy
from shapely.ops import unary_union
from skimage.graph import MCP_Geometric

ROOT = Path(__file__).resolve().parents[1]
D, O = ROOT / "data", ROOT / "out"
# Natural Earth 10m land: https://raw.githubusercontent.com/nvkelso/natural-earth-vector/master/geojson/ne_10m_land.geojson
LAND_GEOJSON = Path(os.environ.get("NE_LAND", ROOT / "data" / "ne_10m_land.geojson"))

def doy(m, d):  # day of year, 0-based, non-leap
    return sum([31,28,31,30,31,30,31,31,30,31,30,31][:m-1]) + d - 1

def hav(lat1, lon1, lat2, lon2):
    p = np.radians
    a = np.sin(p(lat2-lat1)/2)**2 + np.cos(p(lat1))*np.cos(p(lat2))*np.sin(p(lon2-lon1)/2)**2
    return 6371.0 * 2 * np.arcsin(np.sqrt(a))

# ----------------------------------------------------------------- parameters
SPEED = {  # km per day over routed sea distance
    "fair": 120.0,     # monsoon astern, open sea (Surat-Ormus 15-20 d; Ormus-Surat Mar 14-15 d)
    "reach": 85.0,     # long westbound hauls round Ceylon (Malacca-Goa c.48-50 d)
    "working": 60.0,   # off-season or cross winds (Ormus-Surat Nov-Feb 30-35 d)
    "coastal": 60.0}   # coasting with port calls
HANDLING_DAYS = 1.0
LAND = {  # terrain: (km/day, sinuosity)
    "plains": (28.0, 1.25), "hill": (22.0, 1.35), "mountain": (16.0, 1.5),
    "desert": (24.0, 1.30), "river_flat": (30.0, 1.30)}
RIVER = {"indus_down": 36.0, "indus_up": 26.0, "ganges_up_factor": 3.0}
FERRY_DAYS = {("BAB","HRM"): 1.0, ("JAF","NAG"): 2.0}
GROUP = {"SI":"WIND","GJ":"WIND","KK":"WIND","ML":"WIND","CY":"CEY","CO":"COR",
         "BE":"BEN","BU":"EAST","ST":"EAST","PG":"GULF","OM":"GULF","SA":"ARAB",
         "RS":"RED","HA":"AFR"}
CLOSURES = {  # zone: [(start, end)] no sailing out of or into these ports
    "GJ": [(doy(5,10), doy(8,15))], "SI": [(doy(5,10), doy(8,15))],
    "KK": [(doy(5,15), doy(8,10))], "ML": [(doy(5,15), doy(8,10))],
    "CO": [(doy(10,15), doy(12,10))]}
CLOSURE_SRC = {"GJ":"BAR1584;GUJ2024","SI":"BAR1584;GUJ2024","KK":"BAR1584",
               "ML":"BAR1584","CO":"CTP;MODEL"}
YR = [(0, 364)]
W = {"WIND","GULF","ARAB","RED","AFR"}
E = {"COR","BEN","EAST"}

def rule(gf, gt, kind):
    """return (rule_id, [(start,end,speed)], source)"""
    if gf == gt:
        return "R13 same-coast", [(0,364,"coastal" if kind=="coastal" else "fair")], "MODEL"
    s = lambda a,b,sp: (a,b,sp)
    if kind == "coastal" and {gf,gt} in ({"ARAB","AFR"},{"RED","AFR"},{"CEY","WIND"},{"CEY","COR"}):
        return "R12 short coastal", [(0,364,"coastal")], "MODEL"
    if {gf,gt} in ({"CEY","WIND"},{"CEY","COR"}):
        return "R12 around Comorin", [(0,364,"working")], "MODEL"
    if gf in ("WIND","CEY") and gt == "GULF":
        return "R01 India to Gulf, NE monsoon", [s(doy(10,1),doy(2,28),"fair")], "TAV1676"
    if gf == "GULF" and gt in ("WIND","CEY"):
        return "R02 Gulf to India", [s(doy(3,1),doy(4,25),"fair"), s(doy(9,1),doy(2,28),"working")], "TAV1676;BAR1584;GUJ2024;BEA2019"
    if gf in ("WIND","CEY") and gt in ("ARAB","RED"):
        return "R03 India to Red Sea/Aden", [s(doy(8,25),doy(2,15),"fair")], "BAR1584;BEA2019"
    if gf in ("ARAB","RED") and gt in ("WIND","CEY"):
        return "R04 Red Sea/Aden to India", [s(doy(3,1),doy(4,20),"fair"), s(doy(7,20),doy(9,10),"fair")], "BEA2019;BAR1584"
    if gf == "GULF" and gt in ("ARAB","RED"):
        return "R05a Gulf to Arabia", [s(doy(11,1),doy(3,15),"fair")], "BAR1584;MODEL"
    if gf in ("ARAB","RED") and gt == "GULF":
        return "R05b Arabia to Gulf", [s(doy(4,1),doy(5,20),"working"), s(doy(8,15),doy(10,15),"working")], "MODEL"
    if gt == "AFR" and gf in ("WIND","GULF","CEY"):
        return "R06a India/Gulf to East Africa", [s(doy(11,1),doy(2,28),"fair")], "BAR1584"
    if gf == "AFR" and gt in ("WIND","GULF","CEY"):
        return "R06b East Africa to India/Gulf", [s(doy(3,25),doy(5,5),"fair"), s(doy(8,1),doy(9,15),"fair")], "BAR1584;MODEL"
    if gf in ("ARAB","RED") and gt == "AFR":
        return "R06c Arabia to East Africa", [s(doy(10,15),doy(3,31),"fair")], "MODEL"
    if gf == "AFR" and gt in ("ARAB","RED"):
        return "R06d East Africa to Arabia", [s(doy(4,1),doy(9,30),"fair")], "MODEL"
    if gf == "ARAB" and gt == "RED":
        return "R15a into the Red Sea", [s(doy(10,1),doy(5,15),"working")], "MODEL"
    if gf == "RED" and gt == "ARAB":
        return "R15b out of the Red Sea", [(0,364,"fair")], "MODEL"
    if gf in W and gt in E:
        return "R07 west to Bay/Straits", [s(doy(3,20),doy(5,5),"fair"), s(doy(8,8),doy(9,30),"fair")], "BEA2019;BAR1584"
    if gf in E and gt in W:
        return "R08 Bay/Straits to west", [s(doy(12,1),doy(3,1),"reach"), s(doy(9,1),doy(9,25),"reach")], "BAR1584"
    if gf in ("COR","BEN","CEY") and gt == "EAST":
        return "R09 Bay west-to-east", [s(doy(1,15),doy(2,15),"fair"), s(doy(4,1),doy(9,20),"fair")], "CTP;VGL2008;PRA"
    if gf == "EAST" and gt in ("COR","BEN","CEY"):
        return "R10 Bay east-to-west", [s(doy(11,15),doy(3,22),"fair")], "VGL2008;CTP;PRA"
    if gf == "BEN" and gt in ("COR","CEY"):
        return "R11a Bengal to Coromandel", [s(doy(10,15),doy(3,31),"fair")], "MODEL"
    if gf in ("COR","CEY") and gt == "BEN":
        return "R11b Coromandel to Bengal", [s(doy(3,1),doy(9,30),"fair")], "MODEL"
    raise ValueError((gf, gt, kind))

def in_win(d, a, b):
    d %= 365
    return a <= d <= b if a <= b else (d >= a or d <= b)

def closed(zone, d):
    return any(in_win(d, a, b) for a, b in CLOSURES.get(zone, []))

# ------------------------------------------------------------------- nodes
nodes = pd.read_csv(D/"nodes.csv")
nodes["port_access_days"] = nodes["port_access_days"].fillna(0)
idx = {r.id: i for i, r in nodes.iterrows()}
N = len(nodes)
geo = hav(nodes.lat.values[:,None], nodes.lon.values[:,None], nodes.lat.values[None,:], nodes.lon.values[None,:])

# ------------------------------------------------------------ ocean grid
RES, LON0, LON1, LAT0, LAT1 = 0.1, 30.0, 106.0, -8.0, 33.0
lons = np.arange(LON0, LON1, RES) + RES/2
lats = np.arange(LAT1, LAT0, -RES) - RES/2
LON, LAT = np.meshgrid(lons, lats)
land = gpd.read_file(LAND_GEOJSON).cx[LON0-1:LON1+1, LAT0-1:LAT1+1]
landgeom = unary_union(land.geometry.values)
is_land = contains_xy(landgeom, LON, LAT)
# Adam's Bridge / Palk Strait: too shallow for ocean-going ships -> force round Ceylon
is_land |= (LON > 79.05) & (LON < 79.95) & (LAT > 8.85) & (LAT < 9.45)
from scipy import ndimage
lab, _ = ndimage.label(~is_land, structure=np.ones((3,3)))
main = lab[int((LAT1-10)/RES), int((65-LON0)/RES)]          # open Arabian Sea cell
is_land |= (lab != main)                                    # drop lakes and enclosed water
cost = np.where(is_land, np.inf, 1.0)
ocean_rc = np.argwhere(~is_land)

def snap(lat, lon):
    d = (lats[ocean_rc[:,0]] - lat)**2 + ((lons[ocean_rc[:,1]] - lon) * math.cos(math.radians(lat)))**2
    r, c = ocean_rc[d.argmin()]
    return int(r), int(c)

ports = nodes[nodes.kind == "port"]
snapcell = {r.id: snap(r.lat, r.lon) for r in ports.itertuples()}

COASTAL = """JED-MOC JED-MSW MSW-MOC MOC-ADN MOC-ZEI ADN-ZEI ADN-BER ZEI-BER ADN-SHR SHR-ZFR SHR-SOC
ZFR-MCT ZFR-SOC MCT-HRM MCT-BAB HRM-BSR BAB-BSR MCT-GWD GWD-HRM GWD-BAB GWD-LHB BER-MOG MOG-MAL MAL-MOM
LHB-DIU DIU-CMB DIU-SUR CMB-BRC BRC-SUR SUR-DAM DAM-BAS BAS-CHL CHL-DAB DAB-GOA GOA-BTK BTK-MNG MNG-CLT
CLT-COK COK-QLN QLN-TUT QLN-COL QLN-GAL COK-MLE CLT-MLE GAL-MLE TUT-COL TUT-JAF COL-GAL TUT-NAG JAF-NAG
NAG-MAD MAD-PUL PUL-MSP MSP-BLS BLS-HUG HUG-CTG CTG-MRU MRU-SYR SYR-MRG MRG-KED KED-ACH KED-MLK ACH-MLK MRG-ACH""".split()
CROSSING = """ADN-SUR ADN-DIU ADN-GOA ADN-CLT MOC-SUR MOC-DIU MOC-GOA MOC-CLT MOC-MSP JED-SUR JED-DIU SHR-SUR SHR-CLT
SOC-GOA SOC-MOG HRM-SUR HRM-DIU HRM-GOA HRM-CHL HRM-LHB BAB-SUR BAB-LHB BAB-GOA BAB-MSP HRM-MSP MCT-SUR MCT-DIU
MCT-CLT BSR-SUR MOM-GOA MAL-GOA MAL-DIU MOG-DIU MAL-CLT SUR-ACH SUR-MLK GOA-MLK GOA-SYR CLT-ACH COK-MLK MOC-ACH
DIU-MLK SUR-MSP GOA-HUG MSP-SYR MSP-MRG MSP-ACH PUL-ACH PUL-MLK NAG-ACH NAG-MLK NAG-KED MAD-SYR HUG-SYR
HUG-MLK HUG-ACH BLS-ACH BLS-MRG COL-ACH GAL-ACH GAL-MLK CTG-ACH MLE-ACH COL-MSP GAL-HUG""".split()

sea_rows, paths_geo = [], {}
mcp_cache = {}
def sea_km(a, b):
    if a not in mcp_cache:
        m = MCP_Geometric(cost, fully_connected=True)
        m.find_costs([snapcell[a]])
        mcp_cache[a] = m
    path = np.array(mcp_cache[a].traceback(snapcell[b]))
    pl, pn = lats[path[:,0]], lons[path[:,1]]
    km = float(hav(pl[:-1], pn[:-1], pl[1:], pn[1:]).sum())
    return km, path

for kind, pairs in (("coastal", COASTAL), ("crossing", CROSSING)):
    for p in pairs:
        a, b = p.split("-")
        km, path = sea_km(a, b)
        paths_geo[f"{a}-{b}"] = [[round(float(lons[c]),2), round(float(lats[r]),2)] for r, c in path[::4]]
        for f, t in ((a, b), (b, a)):
            zf, zt = nodes.zone[idx[f]], nodes.zone[idx[t]]
            rid, wins, src = rule(GROUP[zf], GROUP[zt], kind)
            sea_rows.append(dict(src=f, dst=t, mode="sea_"+kind, km=round(km,1), rule=rid,
                                 windows=wins, source_id=src, zf=zf, zt=zt))

# -------------------------------------------------------------- land legs
le = pd.read_csv(D/"land_edges.csv"); ch = pd.read_csv(D/"chains.csv").set_index("chain_id")
ATT_RIVER = {("PAT","RAJ"):(6,"TAVTL"), ("PAT","HUG"):(5.5,"ANJ2010"), ("RAJ","DHK"):(7,"TAVTL"),
             ("LHR","MUL"):(11,"ANJ2010")}
land_rows = []
def gkm(a, b): return float(geo[idx[a], idx[b]])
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

for r in le.itertuples():
    pairs = [(r.a, r.b)] if r.directional == 1 else [(r.a, r.b), (r.b, r.a)]
    for f, t in pairs:
        km = gkm(f, t)
        src, note = "MODEL", ""
        if r.mode == "ferry":
            days, rkm = FERRY_DAYS[tuple(sorted((f, t)))] if tuple(sorted((f,t))) in FERRY_DAYS else FERRY_DAYS[(f,t)], km
        elif r.mode == "river":
            rkm = km * 1.3
            if (f, t) in ATT_RIVER:
                days, src = ATT_RIVER[(f, t)]
            elif (t, f) in ATT_RIVER and r.terrain == "river_up":
                days, src = ATT_RIVER[(t, f)][0] * (RIVER["ganges_up_factor"] if f in ("RAJ","HUG","DHK") else 2.5), ATT_RIVER[(t, f)][1] + ";MODEL"
            elif r.terrain == "river_down":
                days = rkm / RIVER["indus_down"]
            elif r.terrain == "river_up":
                days = rkm / (RIVER["indus_up"] if f in ("MUL","SEH","THA") else LAND["river_flat"][0] / RIVER["ganges_up_factor"])
            else:
                days = rkm / LAND["river_flat"][0]
        else:
            rate, sin = LAND[r.terrain]
            rkm = km * sin
            key = frozenset((f, t))
            if isinstance(r.chain_id, str) and key in chain_alloc:
                days, src, cid = chain_alloc[key]
                note = f"allocated from chain {cid}"
            else:
                days = rkm / rate
        land_rows.append(dict(src=f, dst=t, mode=r.mode, terrain=r.terrain, km=round(rkm,1),
                              base_days=round(days,2), source_id=src, note=(note or (r.notes if isinstance(r.notes,str) else ""))))

def monsoon_region(n):
    la, lo = nodes.lat[idx[n]], nodes.lon[idx[n]]
    return 8 <= la <= 30.5 and 68 <= lo <= 93
def land_mult(f, t, terrain, d):
    d %= 365
    if (f, t) in (("LHR","SXR"),("SXR","LHR")) and in_win(d, doy(12,1), doy(3,31)):
        return math.inf
    m = 1.0
    if terrain not in ("desert",) and monsoon_region(f) and monsoon_region(t) and in_win(d, doy(6,15), doy(9,30)):
        m *= 1.5
    if {f,t} in ({"KDH","KBL"},{"KBL","PSH"}) and in_win(d, doy(12,1), doy(2,28)):
        m *= 1.3
    return m

# --------------------------------------------- per-edge arrival function tables
H = 365 * 3
edges = []   # (u, v, A[t] earliest arrival offset, Dep[t] chosen departure offset, Mov[t])
def finalize(raw, mov):
    A = np.full(365, np.inf); Dp = np.full(365, np.inf); Mv = np.full(365, np.inf)
    best, bestd, bestm = np.inf, np.inf, np.inf
    suf = np.full(H, np.inf); sufd = np.full(H, -1);
    for d in range(H-1, -1, -1):
        if raw[d] < best: best, bestd, bestm = raw[d], d, mov[d]
        if d < 365: A[d], Dp[d], Mv[d] = best - d, bestd - d, bestm
    return A, Dp, Mv

for r in sea_rows:
    u, v = r["src"], r["dst"]
    acc = nodes.port_access_days[idx[u]] + nodes.port_access_days[idx[v]]
    raw = np.full(H, np.inf); mov = np.full(H, np.inf)
    for d in range(H):
        if closed(r["zf"], d): continue
        for a, b, sp in r["windows"]:
            if in_win(d, a, b):
                dur = r["km"] / SPEED["coastal" if r["mode"]=="sea_coastal" else sp] + HANDLING_DAYS + acc
                if not closed(r["zt"], d + dur):
                    if d + dur < raw[d]: raw[d], mov[d] = d + dur, dur
    A, Dp, Mv = finalize(raw, mov)
    r["base_days_fair"] = round(r["km"]/SPEED["coastal" if r["mode"]=="sea_coastal" else "fair"] + HANDLING_DAYS + acc, 1)
    edges.append((idx[u], idx[v], A, Dp, Mv))
for r in land_rows:
    raw = np.full(H, np.inf); mov = np.full(H, np.inf)
    for d in range(H):
        m = land_mult(r["src"], r["dst"], r["terrain"], d)
        if math.isfinite(m):
            raw[d], mov[d] = d + r["base_days"]*m, r["base_days"]*m
    A, Dp, Mv = finalize(raw, mov)
    edges.append((idx[r["src"]], idx[r["dst"]], A, Dp, Mv))

adj = [[] for _ in range(N)]
for e in edges: adj[e[0]].append(e)

def td_dijkstra(s, t0):
    T = np.full(N, np.inf); Wt = np.full(N, np.inf); T[s] = 0.0; Wt[s] = 0.0
    pq = [(0.0, s)]; done = np.zeros(N, bool)
    while pq:
        tt, u = heapq.heappop(pq)
        if done[u]: continue
        done[u] = True
        for (_, v, A, Dp, Mv) in adj[u]:
            now = t0 + tt
            k = int(math.ceil(now - 1e-9)); slack = k - now
            a = A[k % 365]
            if not math.isfinite(a): continue
            cand = tt + slack + a
            if cand < T[v] - 1e-9:
                T[v] = cand
                Wt[v] = max(0.0, Wt[u] + slack + (a - Mv[k % 365]))
                heapq.heappush(pq, (cand, v))
    return T, Wt

MONTHS = ["Jan","Feb","Mar","Apr","May","Jun","Jul","Aug","Sep","Oct","Nov","Dec"]
ids = list(nodes.id)
O.mkdir(exist_ok=True)
allT = np.zeros((12, N, N)); allW = np.zeros((12, N, N))
for m in range(12):
    t0 = doy(m+1, 15)
    for s in range(N):
        allT[m, s], allW[m, s] = td_dijkstra(s, t0)
    pd.DataFrame(allT[m].round(1), index=ids, columns=ids).to_csv(O/f"tt_month_{m+1:02d}_{MONTHS[m]}.csv")
    pd.DataFrame(allW[m].round(1), index=ids, columns=ids).to_csv(O/f"wait_month_{m+1:02d}_{MONTHS[m]}.csv")
    sym = (allT[m] + allT[m].T) / 2
    pd.DataFrame(sym.round(1), index=ids, columns=ids).to_csv(O/f"tt_sym_month_{m+1:02d}_{MONTHS[m]}.csv")
pd.DataFrame(allT.mean(0).round(1), index=ids, columns=ids).to_csv(O/"tt_annual_mean.csv")
pd.DataFrame(geo.round(0), index=ids, columns=ids).to_csv(O/"geo_km.csv")
np.save(O/"tt_all_months.npy", allT); np.save(O/"wait_all_months.npy", allW)

# ------------------------------------------------------------- tables out
def fmt(w): return "; ".join(f"{pd.Timestamp(2001,1,1)+pd.Timedelta(days=a):%d %b}-{pd.Timestamp(2001,1,1)+pd.Timedelta(days=b):%d %b} ({sp})" for a,b,sp in w)
er = [dict(src=r["src"], dst=r["dst"], mode=r["mode"], km=r["km"], base_days=r["base_days_fair"],
           season_rule=r["rule"], departure_windows=fmt(r["windows"]), source_id=r["source_id"], note="") for r in sea_rows]
er += [dict(src=r["src"], dst=r["dst"], mode=r["mode"]+("/"+r["terrain"] if r["mode"]!="ferry" else ""), km=r["km"],
            base_days=r["base_days"], season_rule="monsoon x1.5 Jun15-Sep30 (S Asia)" if (monsoon_region(r["src"]) and monsoon_region(r["dst"]) and r["terrain"]!="desert") else "",
            departure_windows="", source_id=r["source_id"], note=r["note"]) for r in land_rows]
pd.DataFrame(er).to_csv(D/"edges_directed.csv", index=False)
json.dump(paths_geo, open(D/"sea_paths.json","w"))

rules = {}
for r in sea_rows: rules.setdefault(r["rule"], (r["windows"], r["source_id"]))
pd.DataFrame([dict(rule=k, departure_windows=fmt(v[0]), source_id=v[1]) for k, v in sorted(rules.items())]
             + [dict(rule=f"Port closure {z}", departure_windows="; ".join(f"{pd.Timestamp(2001,1,1)+pd.Timedelta(days=a):%d %b}-{pd.Timestamp(2001,1,1)+pd.Timedelta(days=b):%d %b}" for a,b in w)+" (no departures or arrivals)", source_id=CLOSURE_SRC[z]) for z, w in CLOSURES.items()]
             ).to_csv(D/"sailing_rules.csv", index=False)
pd.DataFrame([dict(parameter=f"sea speed {k}", value=v, unit="km/day", source_id="MODEL; calibrated against TAV1676, BAR1584, PRA") for k,v in SPEED.items()]
             + [dict(parameter="sea handling per leg", value=HANDLING_DAYS, unit="days", source_id="MODEL")]
             + [dict(parameter=f"land {k} rate", value=v[0], unit="km/day", source_id="MODEL; Agra-Surat 35-40 d (TAV1676) implies c. 29 km/day") for k,v in LAND.items()]
             + [dict(parameter=f"land {k} sinuosity", value=v[1], unit="road km / straight km", source_id="MODEL") for k,v in LAND.items()]
             + [dict(parameter="Indus downstream", value=RIVER["indus_down"], unit="km/day", source_id="ANJ2010 (Bomford 1639 Lahore-Multan 11 d)"),
                dict(parameter="Indus upstream", value=RIVER["indus_up"], unit="km/day", source_id="ANJ2010 (Hamilton: Thatta-Lahore 6-7 weeks)"),
                dict(parameter="Ganges upstream factor", value=RIVER["ganges_up_factor"], unit="x downstream", source_id="ANJ2010 (Portuguese frigates c.3x; Mundy c.5x)"),
                dict(parameter="monsoon road penalty", value=1.5, unit="x, Jun 15-Sep 30, S Asia non-desert", source_id="TAV1676 (rains 3-4 months; rivers unfordable 6 weeks-2 months); MODEL"),
                dict(parameter="Lahore-Kashmir closure", value="Dec 1-Mar 31", unit="", source_id="MODEL"),
                dict(parameter="Kandahar-Kabul-Peshawar winter", value=1.3, unit="x Dec-Feb", source_id="MODEL")]
             ).to_csv(D/"speed_params.csv", index=False)

# ------------------------------------------------------------- calibration
CAL = [("SUR","HRM",doy(12,15),"15-20","TAV1676","NE monsoon"),
       ("HRM","SUR",doy(3,15),"14-15","TAV1676","March/early April, wind astern"),
       ("HRM","SUR",doy(1,15),"30-35","TAV1676","Nov-Feb, merchants plan 30-35 days"),
       ("BAB","SUR",doy(3,20),"<=21","GUJ2024","leaving at Navroz"),
       ("GOA","MLK",doy(9,20),"c.35-45","BAR1584","dep 15-30 Sep, arr end Oct"),
       ("GOA","MLK",doy(5,5),"c.41","BAR1584","dep c.5 May, arr c.15 Jun"),
       ("MLK","GOA",doy(2,10),"c.48","BAR1584","dep c.10 Feb, arr end Mar"),
       ("MLK","GOA",doy(9,10),"c.50","BAR1584","dep c.10 Sep, arr end Oct"),
       ("SYR","GOA",doy(1,20),"c.60-75","BAR1584","Pegu dep 15-25 Jan, arr c.25 Mar-early Apr"),
       ("MSP","SYR",doy(9,10),"14-21","PRA;VGL2008","Bay crossing, best 10 Sep"),
       ("SYR","MSP",doy(12,12),"14-21","PRA;VGL2008","Pegu-Coromandel 6-18 Dec"),
       ("AGR","SUR",doy(12,1),"35-40","TAV1676;ANJ2010","Withington 37, Mundy 47"),
       ("AGR","PAT",doy(11,25),"25 (Tavernier 1665); normal 30-35","TAVTL;ANJ2010",""),
       ("AGR","LHR",doy(11,15),"20-22","ANJ2010",""),
       ("BAB","ISF",doy(1,15),"c.24 (stage sum)","POSO",""),
       ("LHR","THA",doy(11,15),"18 (Hamilton) - 40 (Finch) by boat","ANJ2010",""),
       ("SUR","GOL",doy(1,19),"27","TAV1676","Tavernier left Surat 19 Jan 1645")]
cal = []
for a, b, t0, att, src, note in CAL:
    T, Wt = td_dijkstra(idx[a], t0)
    cal.append(dict(origin=a, destination=b, depart=f"{pd.Timestamp(2001,1,1)+pd.Timedelta(days=t0):%d %b}",
                    attested_days=att, model_days=round(T[idx[b]],1), model_wait_days=round(Wt[idx[b]],1),
                    source_id=src, note=note))
pd.DataFrame(cal).to_csv(O/"calibration.csv", index=False)
print(pd.DataFrame(cal).to_string())
print("sea edges", len(sea_rows), "land edges", len(land_rows))
