import pandas as pd, numpy as np
from pathlib import Path
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation
from openpyxl.formatting.rule import ColorScaleRule

R = Path(__file__).resolve().parents[1]; D, O = R/"data", R/"out"
F = "Arial"
H = Font(name=F, bold=True, color="FFFFFF"); HF = PatternFill("solid", fgColor="1D3557")
B = Font(name=F, size=10); BB = Font(name=F, size=10, bold=True); BLUE = Font(name=F, size=10, color="0000FF")
TITLE = Font(name=F, size=14, bold=True); YEL = PatternFill("solid", fgColor="FFFF00")
M = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()

wb = Workbook(); ws0 = wb.active; ws0.title = "README"

def table(ws, df, start_row=1, widths=None, wrap_cols=()):
    for j, c in enumerate(df.columns, 1):
        x = ws.cell(start_row, j, c); x.font = H; x.fill = HF; x.alignment = Alignment(wrap_text=True, vertical="top")
    for i, row in enumerate(df.itertuples(index=False), start_row+1):
        for j, v in enumerate(row, 1):
            if isinstance(v, float) and np.isnan(v): v = None
            x = ws.cell(i, j, v); x.font = B
            if df.columns[j-1] in wrap_cols: x.alignment = Alignment(wrap_text=True, vertical="top")
    for j, c in enumerate(df.columns, 1):
        w = (widths or {}).get(c) or min(60, max(10, int(df[c].astype(str).str.len().quantile(0.9)) + 2, len(c) + 2))
        ws.column_dimensions[get_column_letter(j)].width = w
    ws.freeze_panes = ws.cell(start_row+1, 1)
    ws.auto_filter.ref = f"A{start_row}:{get_column_letter(df.shape[1])}{start_row+len(df)}"

nodes = pd.read_csv(D/"nodes.csv"); ids = list(nodes.id); n = len(ids)

# ---------------- Lookup sheet (formulas)
lk = wb.create_sheet("Lookup")
lk["A1"] = "Travel-time lookup"; lk["A1"].font = TITLE
lk["A2"] = "Edit the yellow cells. Codes are in the Nodes sheet. Departure is on the 15th of the chosen month."; lk["A2"].font = B
labels = [("A4","Origin code"),("A5","Destination code"),("A6","Departure month")]
for c, t in labels: lk[c] = t; lk[c].font = BB
for c, v in (("B4","SUR"),("B5","MLK"),("B6","Mar")):
    lk[c] = v; lk[c].font = BLUE; lk[c].fill = YEL
last = get_column_letter(n+1)
lk["A8"] = "Origin name"; lk["B8"] = f'=INDEX(Nodes!$B$2:$B${n+1},MATCH($B$4,Nodes!$A$2:$A${n+1},0))'
lk["A9"] = "Destination name"; lk["B9"] = f'=INDEX(Nodes!$B$2:$B${n+1},MATCH($B$5,Nodes!$A$2:$A${n+1},0))'
lk["A10"] = "Travel time (days)"
lk["B10"] = f'=INDEX(INDIRECT("\'TT_"&$B$6&"\'!$B$2:${last}${n+1}"),MATCH($B$4,Nodes!$A$2:$A${n+1},0),MATCH($B$5,Nodes!$A$2:$A${n+1},0))'
lk["A11"] = "of which waiting for season or port (days)"
lk["B11"] = f'=INDEX(INDIRECT("\'Wait_"&$B$6&"\'!$B$2:${last}${n+1}"),MATCH($B$4,Nodes!$A$2:$A${n+1},0),MATCH($B$5,Nodes!$A$2:$A${n+1},0))'
lk["A12"] = "Moving (days)"; lk["B12"] = "=B10-B11"
lk["A13"] = "Return trip, same departure month (days)"
lk["B13"] = f'=INDEX(INDIRECT("\'TT_"&$B$6&"\'!$B$2:${last}${n+1}"),MATCH($B$5,Nodes!$A$2:$A${n+1},0),MATCH($B$4,Nodes!$A$2:$A${n+1},0))'
lk["A14"] = "Great-circle distance (km)"
lk["B14"] = f'=INDEX(Geo_km!$B$2:${last}${n+1},MATCH($B$4,Nodes!$A$2:$A${n+1},0),MATCH($B$5,Nodes!$A$2:$A${n+1},0))'
lk["A15"] = "Effective speed (km/day, straight line)"; lk["B15"] = "=IFERROR(B14/B10,0)"
lk["A17"] = "Same pair, every month"; lk["A17"].font = BB
lk["A18"] = "Month"; lk["B18"] = "Days"; lk["C18"] = "Waiting"
for c in ("A18","B18","C18"): lk[c].font = H; lk[c].fill = HF
for k, m in enumerate(M):
    r = 19 + k
    lk[f"A{r}"] = m
    lk[f"B{r}"] = f'=INDEX(\'TT_{m}\'!$B$2:${last}${n+1},MATCH($B$4,Nodes!$A$2:$A${n+1},0),MATCH($B$5,Nodes!$A$2:$A${n+1},0))'
    lk[f"C{r}"] = f'=INDEX(\'Wait_{m}\'!$B$2:${last}${n+1},MATCH($B$4,Nodes!$A$2:$A${n+1},0),MATCH($B$5,Nodes!$A$2:$A${n+1},0))'
for r in range(8, 31):
    for c in "ABC":
        if lk[f"{c}{r}"].font != H: lk[f"{c}{r}"].font = B if c != "A" or r < 19 else B
for r in list(range(10, 16)) + list(range(19, 31)):
    for c in "BC": lk[f"{c}{r}"].number_format = "0.0"
lk["B14"].number_format = "#,##0"
lk.column_dimensions["A"].width = 42; lk.column_dimensions["B"].width = 22; lk.column_dimensions["C"].width = 12
dv = DataValidation(type="list", formula1=f"=Nodes!$A$2:$A${n+1}"); lk.add_data_validation(dv); dv.add("B4"); dv.add("B5")
dv2 = DataValidation(type="list", formula1='"' + ",".join(M) + '"'); lk.add_data_validation(dv2); dv2.add("B6")

# ---------------- data sheets
table(wb.create_sheet("Nodes"), nodes, wrap_cols=("coord_note",))
ch = pd.read_csv(D/"chains.csv"); table(wb.create_sheet("Attested_Journeys"), ch, widths={"days_range":50,"note":55,"route":24}, wrap_cols=("days_range","note"))
cal = pd.read_csv(O/"calibration.csv"); table(wb.create_sheet("Calibration"), cal, widths={"attested_days":30,"note":40})
sr = pd.read_csv(D/"sailing_rules.csv"); table(wb.create_sheet("Sailing_Rules"), sr, widths={"departure_windows":62,"rule":34})
sp = pd.read_csv(D/"speed_params.csv"); table(wb.create_sheet("Speed_Params"), sp, widths={"source_id":60,"unit":36})
ed = pd.read_csv(D/"edges_directed.csv"); table(wb.create_sheet("Edges"), ed, widths={"departure_windows":60,"note":45,"season_rule":30})
A = R/"attest"
if (A/"attestations_with_model.csv").exists():
    at = pd.read_csv(A/"attestations_with_model.csv")
    keep = ["rec_id","journey_id","category","traveller","party","year","origin","origin_id","destination","destination_id","depart_date","arrive_date","calendar","duration_days","duration_type","halts_days","mode","season_month","rounded","grade","verified","model_days","model_wait_days","model_basis","ratio_attested_to_model","exclude_from_fit","in_window","mode_class","proxy","quote","edition","locator","url","notes"]
    at = at[[c for c in keep if c in at.columns]]
    table(wb.create_sheet("Attestations"), at, widths={"traveller":28,"party":24,"origin":20,"destination":20,"quote":50,"edition":45,"notes":60,"url":30,"calendar":18,"proxy":22}, wrap_cols=("quote","notes"))
    table(wb.create_sheet("Attest_Coverage"), pd.read_csv(A/"coverage_summary.csv"), widths={"measure":48,"count":16})
    table(wb.create_sheet("Search_Log"), pd.read_csv(A/"search_log.csv"), widths={"query_or_url":70,"target_source":40,"note":60,"records_added":24}, wrap_cols=("query_or_url","note"))
CV2 = R/"out"/"calibration_v2"
if (CV2/"fit_params.csv").exists():
    table(wb.create_sheet("Model_v2_Fit"), pd.read_csv(CV2/"fit_params.csv"), widths={"parameter":22})
    table(wb.create_sheet("Model_v2_Accuracy"), pd.read_csv(CV2/"accuracy.csv"), widths={"scope":22,"version":30})
if (R/"out/makran/from_gwadar.csv").exists():
    table(wb.create_sheet("From_Gwadar"), pd.read_csv(R/"out/makran/from_gwadar.csv"), widths={"place":18})
src = pd.read_csv(D/"sources.csv"); table(wb.create_sheet("Sources"), src, widths={"citation":60,"what_it_supplies":60,"url":50}, wrap_cols=("citation","what_it_supplies"))

def matrix(name, csv, fmt="0"):
    ws = wb.create_sheet(name); df = pd.read_csv(csv, index_col=0)
    ws.cell(1, 1, "from \\ to").font = H; ws.cell(1, 1).fill = HF
    for j, c in enumerate(df.columns, 2):
        x = ws.cell(1, j, c); x.font = H; x.fill = HF; ws.column_dimensions[get_column_letter(j)].width = 6
    for i, (k, row) in enumerate(df.iterrows(), 2):
        x = ws.cell(i, 1, k); x.font = BB
        for j, v in enumerate(row.values, 2):
            y = ws.cell(i, j, float(v)); y.font = Font(name=F, size=9); y.number_format = fmt
    ws.freeze_panes = "B2"
    rng = f"B2:{get_column_letter(len(df.columns)+1)}{len(df)+1}"
    ws.conditional_formatting.add(rng, ColorScaleRule(start_type="min", start_color="F7FBFF", mid_type="percentile", mid_value=50, mid_color="9ECAE1", end_type="max", end_color="08306B"))
matrix("TT_Annual_Mean", O/"tt_annual_mean.csv")
matrix("Geo_km", O/"geo_km.csv")
for k, m in enumerate(M, 1): matrix(f"TT_{m}", O/f"tt_month_{k:02d}_{m}.csv")
for k, m in enumerate(M, 1): matrix(f"Wait_{m}", O/f"wait_month_{k:02d}_{m}.csv")

# ---------------- README
lines = [
("Seasonal travel-time data: Arabian Sea and Bay of Bengal, c. 1600-1650 (model v2)", TITLE),
("Prototype input for a best-fit (MDS) time-space map. Compiled December 2026. Model v2: rates and traveller profiles fitted to the attestation register.", B),
("", B),
("WHAT IS HERE", BB),
("Lookup: pick two places and a month to read the modelled journey, its waiting component, and the return trip.", B),
("Nodes: 91 places (ports and inland centres) with coordinates, sailing zone, active dates. Kasimbazar, Sialkot, Chanderi and Honawar were added in v2.", B),
("Attested_Journeys: journey times from period sources used directly in the model (Tavernier, English Factory Records via Anjum, Portuguese itineraries).", B),
("Calibration: 17 benchmark journeys from the sources used to build the model, rerun on v2 (in sample by construction).", B),
("Model_v2_Fit: each fitted parameter with its v1 value, 90% bootstrap interval and the number of records informing it. Model_v2_Accuracy: v1 against v2 on the same 105 attested journeys, including v2 with each journey left out of its own fit.", B),
("Attestations: 215 dated or stated journeys from travellers, merchants, armies, fleets, missionaries and couriers (1300s to 1810), each with grade, verification status, quote, edition and its model comparison. Protocol in attest/PROTOCOL.md.", B),
("Attest_Coverage: counts by category, grade, century and mode, and median attested/model ratios. Search_Log: every search and fetch made, with what it yielded.", B),
("Sailing_Rules: seasonal departure windows between sailing zones and port closures, each with its source.", B),
("Speed_Params: daily rates, sinuosity factors, seasonal penalties.", B),
("Edges: every directed leg (276 sea, 188 land/river) with distance, base days, season rule and source.", B),
("Sources: full citations and links for every source code.", B),
("TT_Jan ... TT_Dec: directed travel time in days (row = origin, column = destination), leaving on the 15th of that month.", B),
("Wait_Jan ... Wait_Dec: the part of each journey spent waiting for a sailing window or for a port to reopen.", B),
("TT_Annual_Mean and Geo_km: mean of the twelve months, and straight-line distance for comparison.", B),
("", B),
("HOW THE MODEL WORKS", BB),
("Sea legs are routed over a 0.1 degree ocean grid (Natural Earth 10m land; Adam's Bridge blocked so ships round Ceylon). Days = routed km / speed class. Handling and port access are charged once when boarding and once when landing, so a ship can sail on through a port (v2).", B),
("A sea leg can only start inside its seasonal window and cannot leave or enter a closed port. Otherwise the traveller waits. Waiting is the seasonal signal.", B),
("Land legs use attested times where a source gives them, allocated along multi-stage routes by distance (Tavernier's coss for Surat-Agra). Other roads use rate x sinuosity by terrain.", B),
("Roads and rivers in monsoon South Asia run 1.48x slower from 15 June to 30 September (fitted; v1 1.5). Lahore and Sialkot to Kashmir are closed December to March.", B),
("Each matrix is an earliest-arrival search from every origin. Travellers may wait at any node and change between land, river and sea.", B),
("Traveller profile: a merchant moving with caravans or on merchant ships. Fitted land multipliers in v2: carts 1.20, full armies 1.74, forced marches 0.42, couriers 0.49 (the last two rest on two records each and are provisional). Matrices for each profile are in out/profiles.", B),
("", B),
("READING THE NUMBERS", BB),
("Matrices are asymmetric. In April the mean difference between i->j and j->i is about 55 days. For MDS, either symmetrise (tt_sym CSV files) or fit both directions.", B),
("The annual MDS time map on v2 has Kruskal stress-1 0.121 (v1: 0.131), 1 day = 30.5 km of map. Figures: out/mds/time_map_annual_v2.png and out/makran/makran_time_map.png.", B),
("From_Gwadar: travel from Gwadar on the Makran coast to every place: annual mean, best and worst month, waiting, and the days back.", B),
("", B),
("KNOWN GAPS AND MODEL ASSUMPTIONS (source code MODEL)", BB),
("Makran and Balochistan: legs are rate based. Pottinger's 1810 route Kalat to Kerman by Nushki and Bampur was added in v2 and matches his times within the record's spread, but it is one traveller outside the window.", B),
("Red Sea internal winds, Arabia-to-Gulf windows, the Bengal-Coromandel coastal seasons, and East African windows outside Barret are general monsoon knowledge, not period-attested.", B),
("Pegu-Goa (Barret c. 60-75 days with calls) runs faster in the model (46) because it assumes a direct passage.", B),
("Hormuz (to 1622) and Bandar Abbas (from 1622) are both kept. Drop one for a dated snapshot.", B),
("Lahri Bandar's position is approximate.", B),
("", B),
("COLOR KEY", BB),
("Yellow fill with blue text: cells to edit (Lookup sheet only). Matrix shading runs light (short) to dark (long).", B),
("To change a rule or a rate, edit the CSV in data/ and rerun scripts/build_model.py, then make_workbook.py.", B),
]
for i, (t, f) in enumerate(lines, 1):
    c = ws0.cell(i, 1, t); c.font = f; c.alignment = Alignment(wrap_text=True, vertical="top")
ws0.column_dimensions["A"].width = 140

wb.save(O/"Indian_Ocean_travel_time_c1600-1650.xlsx")
print("saved")
