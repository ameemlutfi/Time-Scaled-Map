# Attestation register: data dictionary

One row is one attested leg: a journey between two named places with a duration that a source states or that its dates give. Legs of one trip share a `journey_id`. The same rows are in `attestations.csv` and `attestations.jsonl`. `attestations_with_model.csv` adds the model comparison. The search rules, grades and verification levels are set out in `PROTOCOL.md`.

| Field | Meaning |
|---|---|
| `rec_id` | Record id, a source prefix and a number (MUN-06 is Mundy, leg 6) |
| `journey_id` | The trip this leg belongs to |
| `category` | T traveller, M merchant, N navigator or fleet, A army, R religious, C courier |
| `traveller`, `party` | Who travelled, and with what (carts, fleet, embassy, courier) |
| `year` | Year of departure |
| `origin`, `destination` | Place names as the source gives them, with modern forms |
| `origin_id`, `destination_id` | Place codes: model places in `data/nodes.csv`, others in `attest/places_extra.csv` |
| `depart_date`, `arrive_date` | Dates as printed, ISO where possible. Hijri dates are given with their Julian equivalent in brackets |
| `calendar` | Julian, Gregorian or Hijri, and how any conversion was made |
| `duration_days` | Days between departure and arrival, or the stated duration |
| `duration_type` | `dated` (from two dates), `stated` (the source gives a number of days), `elapsed` |
| `halts_days` | Days of halt inside the duration, where the source shows them |
| `mode` | land, sea, sea_coastal, river_down, river_up, mixed, unspecified |
| `season_month` | Month of departure in the Gregorian calendar, 1 to 12 |
| `rounded` | 1 if the figure looks rounded in the source (a month, forty days) |
| `grade` | A dated primary, B stated primary, C scholarly secondary, D general or inferred |
| `verified` | V0 read once from the text, V1 read again independently, V2 checked by hand against the printed edition |
| `quote` | The words in the source that give the date or duration (short) |
| `edition`, `locator`, `url` | Edition read, page or chapter, and an online copy |
| `notes` | Halts, conflicts with other records, OCR problems, and flags: SUPERSEDED, UPPER BOUND, SLOW CARAVAN, DETOUR, OUTSIDE WINDOW |

Added in `attestations_with_model.csv`:

| Field | Meaning |
|---|---|
| `model_origin`, `model_destination`, `proxy` | The model places used, and any stand in within 100 km |
| `model_days`, `model_wait_days`, `model_basis` | Merchant model time, waiting part, and whether it uses the dated month or the best month |
| `ratio_attested_to_model` | Attested days divided by model days |
| `v2_profile`, `v2_model_days`, `v2_ratio_in_sample`, `v2_ratio_journey_left_out` | The fitted model with the traveller's profile (cart, army, courier), by the same mode of travel, in sample and with the journey left out of the fit |
| `exclude_from_fit`, `in_window`, `mode_class` | Flags used in calibration |
