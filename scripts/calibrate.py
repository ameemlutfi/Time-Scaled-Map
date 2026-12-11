"""
Fit model rates and traveller profiles to the attestation register.

Design
- Unit of record: one attested leg (rec_id) within a journey (journey_id). All usable
  records are fitted. Out-of-sample accuracy comes from leaving one whole journey out
  at a time, so no leg is predicted by a fit that saw another leg of the same journey.
- Records used to build the model (USED_IN_MODEL), flagged records (superseded,
  upper bounds, detours) and records without a model origin and destination are left out.
- For each record the model route is traced at the attested departure day
  (Gregorian), or for route statements at the best month. Its time is split into
  physical components (road km by terrain, chain days, river days, sea km by class,
  number of sea legs, port access days, waiting). Predicted time is then a closed
  form in the parameters, so the fit is fast. Routes are retraced after each fit
  (3 rounds) because faster or slower legs can change the chosen route.
- Loss: weighted robust least squares (soft L1, scale 0.3) on log(attested / model),
  plus log normal priors centred on the v1 values, so thinly attested parameters
  stay near the expert guess instead of chasing a few records.
- Evaluation: v1 as delivered, v2 structure with v1 rates, v2 fitted (in sample) and
  v2 fitted leaving the journey out (out of sample, routes held at the final fit).

Writes data/params.json (fitted) and out/calibration_v2/*.csv, *.png
"""
import json, copy, hashlib, math, sys
from pathlib import Path
import numpy as np, pandas as pd
from scipy.optimize import least_squares
import build_model as bm
import attest_utils as au

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "out" / "calibration_v2"; OUT.mkdir(parents=True, exist_ok=True)
TEST_SHARE = 0.30
P_V1 = json.load(open(ROOT/"data/params_v1.json"))
P_START = json.load(open(ROOT/"data/params_v2_unfitted.json"))   # v2 structure (rule fixes, through sailing), v1 rates
PROFILES = ["merchant", "cart", "army_full", "army_forced", "courier"]
TERRAINS = ["plains", "hill", "mountain", "desert"]

# ------------------------------------------------------------------ parameters
# name, getter, setter, prior centre (v1), prior sd (log), bounds
def _set_rate(t):
    def f(P, v): P["land"][t][0] = v
    return f
SPEC = [(f"rate_{t}", (lambda t: lambda P: P["land"][t][0])(t), _set_rate(t), P_V1["land"][t][0], 0.35, (5, 80)) for t in TERRAINS]
SPEC += [
 ("river_scale", lambda P: P["river"]["scale"], lambda P, v: P["river"].__setitem__("scale", v), 1.0, 0.5, (0.1, 5)),
 ("monsoon_penalty", lambda P: P["monsoon"]["penalty"], lambda P, v: P["monsoon"].__setitem__("penalty", v), 1.5, 0.25, (1.0, 3.0)),
 ("sea_open_scale", lambda P: P.get("sea_open_scale", 1.0), lambda P, v: P.__setitem__("sea_open_scale", v), 1.0, 0.3, (0.4, 2.5)),
 ("coastal_speed", lambda P: P["sea_speed"]["coastal"], lambda P, v: P["sea_speed"].__setitem__("coastal", v), 60.0, 0.4, (20, 200)),
 ("handling_days", lambda P: P["handling_days"], lambda P, v: P.__setitem__("handling_days", v), 1.0, 0.7, (0.05, 4)),
 ("access_scale", lambda P: P["access_scale"], lambda P, v: P.__setitem__("access_scale", v), 1.0, 0.7, (0.05, 4)),
]
for p in PROFILES[1:]:
    SPEC.append((f"profile_{p}", (lambda p: lambda P: P["profiles"].get(p, {"land": 1.0})["land"])(p),
                 (lambda p: lambda P, v: P["profiles"].setdefault(p, {}).__setitem__("land", v))(p), 1.0, 1.0, (0.1, 8)))
NAMES = [s[0] for s in SPEC]
V1_SEA = dict(P_V1["sea_speed"])

def apply(P, x):
    P = copy.deepcopy(P)
    for (name, get, set_, *_), v in zip(SPEC, x): set_(P, float(v))
    s = P.get("sea_open_scale", 1.0)
    for k in ("fair", "reach", "working"): P["sea_speed"][k] = V1_SEA[k] / s
    for p in PROFILES:
        P["profiles"].setdefault(p, {}).setdefault("land", 1.0)
    return P

def current(P): return np.array([get(P) for _, get, *_ in SPEC])

# ------------------------------------------------------------------ records
def records(M):
    pl = au.Places(M.ids); out = []
    for r in au.load_register():
        ok, why = au.usable(r)
        o, po = pl.to_model(r.get("origin_id")); t, pt = pl.to_model(r.get("destination_id"))
        if not (o and t and o != t): ok, why = False, why or "no model origin or destination"
        out.append(dict(rec=r, rec_id=r["rec_id"], journey_id=r["journey_id"], usable=ok, why=why, o=o, t=t,
                        proxy="; ".join(x for x in (po, pt) if x),
                        d0=au.greg_doy(r.get("depart_date"), r.get("calendar")),
                        sm=r.get("season_month"), att=float(r["duration_days"]) if ok else None,
                        w=au.weight(r), profile=au.profile_of(r),
                        mode=("sea" if str(r.get("mode","")).startswith("sea") else "river" if str(r.get("mode","")).startswith("river")
                              else "any" if str(r.get("mode","")) in ("", "unspecified", "mixed", "None") else "land")))
    return out

def depart_days(x):
    if x["d0"] is not None: return [x["d0"]], "dated day"
    try:
        m = int(float(x["sm"]))
        return [bm.doy(m, 15)], f"month {m}"
    except (TypeError, ValueError):
        return [bm.doy(m, 15) for m in range(1, 13)], "best month"

KINDS = {"land": {"land", "ferry"}, "river": {"river", "land", "ferry"}, "sea": {"sea", "ferry"}, "any": None}

def model_time(models, x):
    """model time by the same means of travel as the record (land, river or sea);
    falls back to all modes when the model has no route by that means"""
    M = models[x["profile"]] if x["profile"] in models else models["merchant"]
    days, basis = depart_days(x)
    for kinds in ((KINDS[x["mode"]], None) if KINDS[x["mode"]] else (None,)):
        best = None
        for d in days:
            T, Wt = M.td_dijkstra(M.idx[x["o"]], d, kinds=kinds)
            v = T[M.idx[x["t"]]]
            if math.isfinite(v) and (best is None or v < best[0]): best = (v, Wt[M.idx[x["t"]]], d, kinds)
        if best: return best, basis + ("" if kinds else ", all modes")
    return None, basis

def components(M, P, x, d, kinds=None):
    rt = M.route(x["o"], x["t"], d, kinds=kinds)
    if rt is None: return None
    c = dict(W=0.0, chain_dry=0.0, chain_mon=0.0, rivm_dry=0.0, rivm_mon=0.0, riva_dry=0.0, riva_mon=0.0, ferry=0.0,
             open0=0.0, coast_km=0.0, legs=0, acc=0.0)
    for t in TERRAINS: c[f"km_{t}_dry"] = c[f"km_{t}_mon"] = 0.0
    c["km_rf_dry"] = c["km_rf_mon"] = 0.0
    for l in rt["legs"]:
        c["W"] += l["wait"]
        if l["kind"] == "sea":
            c["legs"] += 1 if l.get("board", True) else 0; c["acc"] += l["acc_raw"]
            if l["coastal"]: c["coast_km"] += l["km"]
            else: c["open0"] += l["km"] / V1_SEA[l["speed"]]
        elif l["kind"] == "land":
            sfx = "mon" if l["monsoon"] else "dry"
            if l["chain"]:
                c[f"chain_{sfx}"] += l["base"] / P.get("chain_scale", 1.0) * l["winter"]
            elif l["terrain"] in TERRAINS:
                c[f"km_{l['terrain']}_{sfx}"] += l["base"] * P["land"][l["terrain"]][0] * l["winter"]
            else:
                c[f"km_rf_{sfx}"] += l["base"] * P["land"][l["terrain"]][0] * l["winter"]
        elif l["kind"] == "river":
            sfx = "mon" if l.get("monsoon") else "dry"
            if l["src_id"] == "MODEL": c[f"rivm_{sfx}"] += l["base"] / P["river"].get("scale", 1.0)
            else: c[f"riva_{sfx}"] += l["base"]
        else:
            c["ferry"] += l["base"]
    return c

def predict(c, P, profile):
    pen = P["monsoon"]["penalty"]
    pi = P["profiles"].get(profile, {"land": 1.0})["land"]
    land = sum((c[f"km_{t}_dry"] + pen * c[f"km_{t}_mon"]) / P["land"][t][0] for t in TERRAINS)
    land += (c["km_rf_dry"] + pen * c["km_rf_mon"]) / P["land"]["river_flat"][0]
    land += c["chain_dry"] + pen * c["chain_mon"]
    river = P["river"]["scale"] * (c["rivm_dry"] + pen * c["rivm_mon"]) + c["riva_dry"] + pen * c["riva_mon"]
    sea = c["open0"] * P.get("sea_open_scale", 1.0) + c["coast_km"] / P["sea_speed"]["coastal"] + P["handling_days"] * c["legs"] + P["access_scale"] * c["acc"]
    return pi * land + river + c["ferry"] + sea + c["W"]

# ------------------------------------------------------------------ fit
def fit(fitset, P0, x0):
    centre = np.array([s[3] for s in SPEC]); sd = np.array([s[4] for s in SPEC])
    lo = np.log([s[5][0] for s in SPEC]); hi = np.log([s[5][1] for s in SPEC])
    def resid(z):
        P = apply(P0, np.exp(z))
        r = [math.sqrt(x["w"]) * (math.log(x["att"]) - math.log(max(predict(x["c"], P, x["profile"]), 0.05))) for x in fitset]
        return np.concatenate([r, (z - np.log(centre)) / sd])
    z0 = np.clip(np.log(x0), lo + 1e-6, hi - 1e-6)
    res = least_squares(resid, z0, bounds=(lo, hi), loss="soft_l1", f_scale=0.3)
    return np.exp(res.x)

def build(P, profiles=PROFILES, data_dir=None):
    return {p: bm.Model(P, p, data_dir=data_dir) for p in profiles}

def evaluate(models, recs, label):
    rows = []
    for x in recs:
        if not x["usable"]: continue
        best, basis = model_time(models, x)
        if best is None: continue
        rows.append(dict(rec_id=x["rec_id"], version=label, model_days=round(best[0], 1), model_wait=round(best[1], 1),
                         ratio=round(x["att"] / best[0], 3), basis=basis))
    return pd.DataFrame(rows)

if __name__ == "__main__":
    # ---------- v1 as delivered (87 nodes, v1 rules, merchant only)
    P1 = json.load(open(ROOT/"data/params_v1.json"))
    M1 = bm.Model(P1, "merchant", data_dir=ROOT/"out/v1_data")
    recs1 = records(M1)
    ev1 = evaluate({"merchant": M1}, recs1, "v1")
    # ---------- v2 structure, v1 rates, merchant only
    P2 = apply(P_START, [s[3] for s in SPEC])
    for k in ("fit",): P2.pop(k, None)
    M2 = bm.Model(P2, "merchant")
    recs = records(M2)
    ev2 = evaluate({"merchant": M2}, recs, "v2_unfitted")
    fitset = [x for x in recs if x["usable"]]
    print("usable", len(fitset), "journeys", len({x["journey_id"] for x in fitset}))
    # ---------- iterative fit
    P, xv = P2, np.array([s[3] for s in SPEC])
    for it in range(3):
        models = build(P)
        keep = []
        for x in fitset:
            M = models[x["profile"]]
            best, _ = model_time(models, x)
            if best is None: continue
            c = components(M, P, x, best[2], best[3])
            if c is None: continue
            x["c"] = c; x["d_used"] = best[2]; keep.append(x)
        xv = fit(keep, P, xv)
        P = apply(P, xv)
        print("round", it + 1, dict(zip(NAMES, np.round(xv, 3))))
    fitset = keep
    # ---------- leave one journey out: out-of-sample prediction for every record
    jids = sorted({x["journey_id"] for x in fitset})
    for j in jids:
        xj = fit([x for x in fitset if x["journey_id"] != j], P2, xv)
        Pj = apply(P, xj)
        for x in fitset:
            if x["journey_id"] == j: x["pred_cv"] = predict(x["c"], Pj, x["profile"])
    # ---------- bootstrap by journey (components held at the final routes)
    rng = np.random.default_rng(7)
    boot = []
    for b in range(200):
        pick = rng.choice(jids, len(jids), replace=True)
        sample = [x for j in pick for x in fitset if x["journey_id"] == j]
        boot.append(fit(sample, P2, xv))
    boot = np.array(boot)
    # ---------- write params with provenance
    n_inf = {}
    for name in NAMES:
        key = {"rate_plains": ["km_plains_dry", "km_plains_mon"], "rate_hill": ["km_hill_dry", "km_hill_mon"],
               "rate_mountain": ["km_mountain_dry", "km_mountain_mon"], "rate_desert": ["km_desert_dry", "km_desert_mon"],
               "river_scale": ["rivm_dry", "rivm_mon"], "monsoon_penalty": ["km_plains_mon", "km_hill_mon", "chain_mon", "rivm_mon", "riva_mon"],
               "sea_open_scale": ["open0"], "coastal_speed": ["coast_km"], "handling_days": ["legs"], "access_scale": ["acc"]}.get(name)
        if key: n_inf[name] = sum(any(x["c"][k] > 0 for k in key) for x in fitset)
        else: n_inf[name] = sum(x["profile"] == name.replace("profile_", "") and x["mode"] != "sea" for x in fitset)
    tab = pd.DataFrame(dict(parameter=NAMES, v1=[s[3] for s in SPEC], fitted=np.round(xv, 3),
                            ci90_low=np.round(np.percentile(boot, 5, axis=0), 3), ci90_high=np.round(np.percentile(boot, 95, axis=0), 3),
                            prior_sd_log=[s[4] for s in SPEC], records_informing=[n_inf[n] for n in NAMES]))
    tab.to_csv(OUT/"fit_params.csv", index=False); print(tab.to_string(index=False))
    P["version"] = "v2 fitted to ATT2026 (passes 1 and 2), December 2026"
    nf = len(fitset)
    for name, row in zip(NAMES, tab.itertuples()):
        src = f"ATT2026 fit (n={row.records_informing} of {nf} fitting records; 90% interval {row.ci90_low} to {row.ci90_high}); prior centred on v1"
        key = {"rate_plains": "land.plains", "rate_hill": "land.hill", "rate_mountain": "land.mountain", "rate_desert": "land.desert",
               "river_scale": "river.scale", "monsoon_penalty": "monsoon.penalty", "coastal_speed": "sea_speed.coastal",
               "handling_days": "handling_days", "access_scale": "access_scale"}.get(name)
        if key: P["param_sources"][key] = src
        elif name == "sea_open_scale":
            for k in ("fair", "reach", "working"): P["param_sources"][f"sea_speed.{k}"] = f"v1 {V1_SEA[k]:g} km/day divided by fitted open sea scale {row.fitted}; " + src
        else:
            p = name.replace("profile_", ""); P["profiles"][p]["source"] = src
    P["profiles"]["merchant"]["source"] = "base profile (=1): merchant with caravans or on merchant ships; attested chains define it"
    P["fit"] = dict(fit_records=nf, validation="leave one journey out", loss="soft_l1 on log ratio, scale 0.3", weights="grade A 1, B 0.8, C 0.5, D 0.3; x0.8 if rounded; x0.5 if after 1750",
                    excluded="records used to build the model; superseded, upper bounds, slow caravans, detours", bootstrap="200 resamples of journeys")
    json.dump(P, open(ROOT/"data/params.json", "w"), indent=1)
    # ---------- evaluate fitted model
    models = build(P)
    ev3 = evaluate(models, recs, "v2_fitted")
    meta = pd.DataFrame([dict(rec_id=x["rec_id"], journey_id=x["journey_id"], profile=x["profile"], mode=x["mode"],
                              ratio_cv=round(x["att"] / x["pred_cv"], 3) if x.get("pred_cv") else None,
                              category=x["rec"].get("category"), grade=x["rec"].get("grade"), attested=x["att"], usable=x["usable"], why=x["why"],
                              o=x["o"], t=x["t"], proxy=x["proxy"]) for x in recs])
    wide = meta.merge(ev1.drop(columns="version").add_suffix("_v1").rename(columns={"rec_id_v1": "rec_id"}), on="rec_id", how="left") \
               .merge(ev2.drop(columns="version").add_suffix("_v2u").rename(columns={"rec_id_v2u": "rec_id"}), on="rec_id", how="left") \
               .merge(ev3.drop(columns="version").add_suffix("_v2").rename(columns={"rec_id_v2": "rec_id"}), on="rec_id", how="left")
    wide.to_csv(OUT/"records_eval.csv", index=False)
    print("written", OUT)
