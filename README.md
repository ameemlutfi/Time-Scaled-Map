# Indian Ocean time map

The Arabian Sea and Bay of Bengal world before engines, redrawn so that distance stands for days of travel. The repository holds three things that can be used separately:

1. **An attestation register.** 215 dated or stated journeys from travellers, merchants, armies, fleets, missionaries and couriers, 14th to early 19th century, each with its quote, edition, page, grade and verification status. See `attest/`.
2. **A seasonal travel time model.** 91 places, 276 sea legs and 188 land and river legs, sailing windows and port closures, fitted to the register. It gives directed travel times for any departure day of the year. See `data/`, `scripts/` and `out/`.
3. **An interactive map.** Winter and summer monsoon, the best fit map for all places, or the whole map seen from one place. See `docs/` (served by GitHub Pages).

## Findings in brief

- The median journey between two places is 63 days leaving in the winter (northeast) monsoon and 78 leaving in the summer (southwest) monsoon. 69% of journeys are slower in summer and 24% faster.
- A flat map holds the winter world well (Kruskal stress 0.11) and the summer world less well (0.16).
- From Gwadar on the Makran coast, Thatta is 12 days in winter and 45 in summer, while Muscat, Hormuz, Isfahan and Kalat do not change. Aden is 41 days out and 116 back in winter, 79 out and 56 back in summer.
- Tested on journeys left out of the fit, 60% of attested times fall within a factor of 1.5 of the model and 85% within a factor of 2.

## What is in the folders

| Folder | Contents |
|---|---|
| `attest/` | The register (`attestations.csv`, `attestations.jsonl`), the search protocol (`PROTOCOL.md`), the data dictionary (`DATA_DICTIONARY.md`), extra place codes, the search log, and the comparison with the model |
| `data/` | Places, land and sea legs, attested chains, model parameters (`params.json`, with the v1 and unfitted versions), sources |
| `scripts/` | Model build, calibration, seasonal fits, maps |
| `out/` | Monthly and seasonal travel time matrices, profiles for carts and armies, the calibration report (`out/calibration_v2/README.md`), MDS fits, figures, an Excel workbook |
| `docs/` | The interactive map (`index.html` and `data.json`) |

## Method in short

Sea legs are routed on a 0.1° ocean grid and may sail only inside seasonal windows drawn from Barret's 1584 monsoon calendar, Tavernier, al Mahri and Bay of Bengal sources. Ports close in the southwest monsoon. Land and river legs use attested journey times where a source gives them and terrain rates elsewhere. Earliest arrival is computed for every departure day. Fourteen parameters (terrain rates, river and sea speeds, handling, the monsoon penalty, and multipliers for carts, armies and couriers) are fitted to the register by robust weighted least squares with priors, validated by leaving one journey out at a time. The full method, results and remaining misfits are in `out/calibration_v2/README.md`.

## Read with care

- Times are for a merchant moving with caravans or merchant ships. Profiles for carts, full armies, forced marches and couriers are in `out/profiles`. The last two rest on two records each.
- Some sailing windows are modelling assumptions, marked `MODEL` in `data/sources.csv` and `data/sailing_rules.csv`: the Gulf to Arabia windows, parts of the Red Sea, the Bengal and Coromandel coasts and East Africa.
- Makran and Baluchistan roads are terrain estimates. There is no coastal road from Gwadar to Sind by Las Bela yet.
- Short coastal hops are still too slow, because one coastal speed covers both ships running along the coast and craft that coast by day and call at ports.
- Register records are verified by a second reading (V1) at most. None has yet been checked by hand against the printed edition (V2).

## Rerun

```
pip install -r requirements.txt
python scripts/build_model.py          # merchant matrices from data/params.json
python scripts/calibrate.py            # refit params.json to the register (about 10 minutes)
python scripts/seasons.py              # winter and summer matrices, fits and docs/data.json
```

`build_model.py` needs Natural Earth 10m land only when a new sea leg is added (`NE_LAND`, or `data/ne_10m_land.geojson`). The map scripts need Natural Earth 50m land (`NE_LAND_50M`, or `data/ne_50m_land.geojson`). Both are public domain from naturalearthdata.com. The terrain layer (`scripts/terrain_layers.py`, which writes `docs/terrain.json`) needs the Natural Earth 10m physical files `ne_10m_geography_regions_polys` and `ne_10m_rivers_lake_centerlines` in a folder named by `NE_DIR`.

## Contributing journeys

New attested journeys are the most useful contribution, above all for the Swahili coast, the Bay of Bengal, the Red Sea, Makran and the 12th and 13th centuries. Open an issue with the "New journey" form, or see `CONTRIBUTING.md`. Every contributor is credited in the release notes.

## Citation and licence

Cite the release you used (see `CITATION.cff`). Data, register and figures: CC BY 4.0 (`LICENSE-DATA.md`). Code: MIT (`LICENSE`).
