# Model v2: fitting the travel time model to the attestation register

December 2026. Scripts: `scripts/calibrate.py`, `scripts/report_v2.py`. Parameters: `data/params.json` (v1 in `params_v1.json`, which reproduces the v1 matrices exactly).

## What changed between v1 and v2

Structure (decided from the evidence, not fitted):

1. **Sailing windows.** India to the Red Sea now runs to 20 March, not 15 February. Middleton's fleet, with Hawkins aboard, left Dabhol on 5 March 1612 Old Style (15 March New Style) and reached Mocha in 29 days (HAW-06). Malabar ports now take arrivals until 31 May, though departures still stop on 15 May. Da Gama anchored off Calicut on 20 May 1498 Julian, 29 May Gregorian (GAM-03). Every dated voyage in the register was checked against the windows. These were the only two contradictions.
2. **Through sailing.** v1 charged a day of handling and the port access days on every sea leg, so a ship coasting past five ports paid five times. v2 charges them once on boarding and once on landing. A ship may sail on through a port, and since the second revision it no longer waits for the start of the next day at a port it passes (the model works in whole days, which had added half a day to a day at every port passed).
3. **New places and routes.** Kasimbazar, Sialkot, Chanderi and Honawar became nodes, so Tavernier's Bengal river legs and Babur's marches could be tested.
   - New crossings: Dabhol to Mocha, Aden and Hormuz (Middleton 1612, Nikitin), and Socotra to Aden (Conti, Jourdain).
   - New roads: the desert road from Kalat to Kerman by Nushki and Bampur that Pottinger took, and the Konkan coast road from Chaul to Dabhol to Goa.
   - All new legs are rate based. None takes its time from the record that prompted it.
4. **Traveller profiles.** A multiplier on land legs for carts, full armies, forced marches and couriers. The merchant profile stays the base and is defined by the attested chains (Tavernier and others).
5. **Like with like.** Each record is compared with a model journey by the same means: land records by road, sea records by sea, river records by river and road. Records whose mode is not stated or is mixed are compared with all modes.

Fitted (14 parameters): four terrain rates, a river scale, the monsoon penalty, an open sea time scale, coastal speed, handling days, a port access scale and four profile multipliers.

## Method

- **Records.** 109 register entries are usable. Three groups are excluded:
  - Nine records whose figures built the model: Tavernier's 1665 legs, his Surat route statements and Finch's Lahore to Thatta. These are in sample by construction.
  - Eight records flagged as superseded, upper bounds, slow caravans or detours.
  - 87 records whose places lie more than 100 km from any model node.
- **Departure day.** Each dated record is routed from its own departure day, converted to the Gregorian calendar (Julian offset by century, Hijri through the published Julian equivalents). Route statements without a date use the best month.
- **Components.** The model route is traced, and its time is split into road kilometres by terrain, chain days, river days, sea kilometres by speed class, boardings, port access days and waiting. Predicted time is then a closed form in the parameters. Routes are traced again after each fit, three rounds in all, because faster legs can change the chosen route.
- **Loss.** Weighted robust least squares (soft L1, scale 0.3) on log(attested / model). Weights: grade A 1, B 0.8, C 0.5, D 0.3, times 0.8 if the figure is rounded, times 0.5 after 1750 (Pottinger).
- **Priors.** Log normal, centred on the v1 values. The standard deviation in log units is 0.35 for rates, 0.25 for the monsoon penalty and 1.0 for the profiles. A parameter that few records touch therefore stays near the v1 guess rather than chasing two journeys.
- **Validation.** Each of the 51 journeys is left out in turn. The fit is redone on the rest, and the left out journey is predicted. No leg is predicted by a fit that saw another leg of the same journey. Routes are held at the final fit for this step.
- **Uncertainty.** 200 bootstrap resamples of whole journeys give 90% intervals.

## Results

On the 105 records comparable in every version (`accuracy.csv`):

| | v1 | v2 structure, v1 rates | v2 fitted | v2, journey left out |
|---|---|---|---|---|
| within a factor of 1.5 | 52% | 56% | 62% | 60% |
| within a factor of 2 | 75% | 81% | 87% | 85% |
| median error factor | 1.43 | 1.38 | 1.33 | 1.36 |
| land, within 1.5 (n 59) | 56% | 61% | 68% | 66% |
| land, within 2 | 81% | 81% | 93% | 90% |
| sea, within 1.5 (n 44) | 48% | 50% | 55% | 52% |
| sea, within 2 | 66% | 80% | 80% | 80% |
| sea, median attested/model | 0.82 | 0.93 | 0.95 | 0.94 |

The left out column is the honest one.
- **Land:** most of the gain comes from the profiles. Mundy's carts went from a median ratio of 1.17 to 1.04, with all 18 now within a factor of 2. Full armies went from a median ratio of 2.11 to 1.34.
- **Sea:** the gain comes from structure (through sailing, the new crossings, the windows). The fitted sea parameters add little.

Fitted parameters (`fit_params.csv`):

| parameter | v1 | v2 | 90% interval | records |
|---|---|---|---|---|
| plains rate, km/day | 28 | 33.8 | 29.2 to 40.0 | 25 |
| hill rate | 22 | 22.0 | 20.6 to 23.8 | 3 |
| mountain rate | 16 | 18.8 | 16.0 to 26.3 | 3 |
| desert rate | 24 | 24.2 | 23.0 to 25.2 | 6 |
| river scale | 1 | 0.92 | 0.74 to 1.00 | 4 |
| monsoon penalty | 1.5 | 1.48 | 1.45 to 1.50 | 6 |
| open sea time scale | 1 | 1.00 | 0.93 to 1.09 | 20 |
| coastal speed, km/day | 60 | 65.4 | 57 to 77 | 35 |
| handling, days per boarding | 1 | 0.99 | 0.88 to 1.09 | 46 |
| port access scale | 1 | 1.03 | 0.98 to 1.13 | 15 |
| carts | 1 | 1.20 | 1.06 to 1.27 | 18 |
| full army | 1 | 1.74 | 1.26 to 2.24 | 6 |
| forced march | 1 | 0.42 | 0.30 to 1.00 | 2 |
| courier | 1 | 0.49 | 0.19 to 1.00 | 2 |

How to read this:
- **Plains roads** are the one clear rate change: about a fifth faster than v1, from 25 records.
- **Mountain roads** move toward Jourdain's Yemen times but stay uncertain.
- **Other rates** stay inside their intervals around the v1 values.
- **Desert rate.** It did not need to change. Pottinger's journey looked fast in v1 because the network sent Kalat to Kerman round by Kandahar and Sistan. Once his own road was in the network, the rate fitted him (40 and 57 days attested, 50 modelled). The fault was a missing route, not a wrong rate.
- **The monsoon penalty and the sea parameters** barely move, and their intervals are narrow. The register confirms these v1 values. It does not merely fail to contradict them.
- **Forced marches and couriers** rest on two records each, and both forced march records come from one journey. Their intervals reach 1.0, and the left out test cannot judge them. Treat 0.42 and 0.49 as provisional.

## What still does not fit

These are the largest residuals with the record left out of its own fit:

- **Short coastal hops are still too slow.**
  - Ma Huan's Quilon to Cochin took a day and a night (model 3.4 days).
  - Hawkins sailed Surat to Dabhol in 5 days (model 8.5 after the through sailing fix, 10.9 before).
  - Cause: not the grid, which adds 0 to 20% on most short runs. One coastal speed covers two kinds of sailing. Ships running straight along the coast made 85 to 200 km a day (median 107). Craft coasting by day and calling at ports made 30 to 55. The fitted 65 matches neither. The model also counts door to door, while most records count from sailing to anchoring.
  - Fix, not yet made: two coastal vessel classes, and a field saying what each record measures.
- **Express travel is not a merchant.** Ibn Battuta's courier ran Multan to Delhi in 5 days (model 14.8 even with the courier profile). Akbar's 1573 ride fits only in sample.
- **The Bhagirathi upstream.** Tavernier went Hughli to Kasimbazar in 3 days against the current (model 16). The up river factor of 3 comes from the Ganges above Patna. A tidal river needs its own rule.
- **Slow fifteenth century voyages.**
  - Abd al-Razzaq took 65 days Honawar to Hormuz, and Santo Stefano 60 days Cambay to Hormuz (model about 22).
  - Da Gama's 1498 return crossing took 89 days.
  - These are storm years, coasting with calls, or early ships. They stay in the data as evidence of spread and are not tuned away.
- **Da Gama's outward crossing.** Malindi to Calicut in 26 days needs about 175 km a day. At the model's fair speed (120) the ship misses the Malabar arrival deadline and waits out the monsoon. One record is not enough to raise the fair speed for all crossings.

## Effect on the matrices

On the 87 places shared with v1, merchant times in v2 are a median 7.5% shorter. 40% of all pairs and months are more than 10% faster, and none is more than 10% slower.
- **Largest falls:** the Konkan to the Red Sea. Dabhol or Bhatkal to Jeddah, Mecca and Massawa is about 34 days shorter, from the new crossings and the later March window.
- **Next:** long journeys that use the plains roads, such as Dabhol to Srinagar, about 30 days shorter.

The full list is in `matrix_change_v1_v2.csv`. Matrices for carts, full armies, forced marches and couriers are in `out/profiles`. The MDS map has been refitted to v2 (out/mds, single annual map time_map_annual_v2.png): stress-1 0.121 against 0.131 in v1, 1 day = 30.5 km of map. The map seen from Gwadar is in out/makran.
