# Protocol: collecting attested journey times, c. 1150 to 1750

Purpose: build a database of journey durations, recorded by people who made the journey or by those who received their reports. It serves as calibration and validation data for the travel time model and its MDS maps. The cutoff is before steam navigation and railways. The start is the 12th century.

## 1. Unit of record

One **attestation** is one journey by one party between two places, for which a source gives either
- (a) a departure date and an arrival date, or
- (b) a stated duration ("in 23 days", "a month's journey"), or
- (c) a count of stages or marches, where the source states that one stage equals one day.

A multi-stage journey gives one record per dated leg, plus one record for the whole journey if the source states it. Records keep a shared `journey_id`.

## 2. Traveller categories (field `category`)

| code | who | typical sources | bias to watch |
|---|---|---|---|
| T | traveller, pilgrim, envoy | Ibn Battuta, Marco Polo, Abd al-Razzaq, Nikitin, Varthema, Pyrard, Della Valle, Thevenot | elite parties, literary rounding ("forty days") |
| M | merchant, factor, broker | Geniza letters, English and Dutch factory records, Tavernier, Hovhannes Joughayetsi, Fitch, Finch, Mundy | business letters give real dates, but the route is often implicit |
| N | navigator, explorer, fleet | da Gama's roteiro, Ma Huan and Fei Xin (Zheng He), Albuquerque, Ibn Majid, al-Mahri, EIC voyage journals | fleets are slower than single ships; record fleet size |
| A | army, campaign, imperial camp | Khazain al-Futuh, Zafarnama, Baburnama, Akbarnama, Mughal and Ottoman campaigns, Nadir Shah | forced marches (record speed) versus a full camp (slow); keep the distinction in `party` |
| R | religious: missionary, Sufi, preacher, hajj | Jesuits (Monserrate, Goes, Xavier, Desideri), Sufi hagiographies, hajj accounts (Gulbadan Begum) | hagiography inflates speed; grade down unless dated |
| C | courier, state post, news | Ibn Battuta on the Delhi post, Mughal dak, Portuguese and EIC overland expresses | a speed ceiling, not typical travel; modelled separately |

## 3. Source tiers and grade (field `grade`)

- **A**: primary source, departure and arrival both dated by the traveller or a contemporary record.
- **B**: primary source, a stated duration or a stage count for a named route.
- **C**: scholarly secondary work citing a primary source with a page reference.
- **D**: general secondary work, or a duration inferred by the compiler (for example from dates in two separate letters).

Literary round numbers (40 days, a month, a year) are flagged `rounded=1` and graded one step down.

## 4. Verification status (field `verified`)

- **V0**: extracted by an automated reader. The quote is recorded, but not yet matched against a second copy.
- **V1**: the quote was re-found in an independent copy or a second fetch of the text, and the numbers match.
- **V2**: checked by a person against a printed or scanned edition (page image).

Only A/B records at V1 or above are used for calibration. C/D records serve to check direction and season.

## 5. Fields

`rec_id, journey_id, category, traveller, party, year, origin, origin_id, destination, destination_id, depart_date, arrive_date, calendar, duration_days, duration_type, halts_days, mode, season_month, rounded, grade, verified, quote, edition, locator, url, notes`

- `party`: single, small party, caravan, fleet, single ship, army (forced march), army (full camp), courier.
- `duration_type`: `elapsed` (departure to arrival, halts included), `moving` (travelling days only), `stated` (as the source gives it), `stages`.
- `calendar`: Julian, Gregorian, Hijri, Old Style English (Julian, year from 25 March), Chinese lunar. Durations are calculated in the source's own calendar, so no conversion is needed when both dates use the same calendar. `season_month` is the Gregorian month of departure.
- `quote`: the shortest passage that carries the number, 25 words or fewer, in the translation used. Pre-1929 public domain translations are preferred.
- `origin_id` and `destination_id` use gazetteer codes (data/nodes.csv). Places outside the gazetteer get a new code with coordinates in `places_extra.csv`.

## 6. Search procedure

**6a. Source-led pass.** Work through the canon (section 7) one source at a time. For each one, find an open full text (Wikisource, Project Gutenberg, archive.org, Hakluyt Society reprints, Packard Humanities, university text collections) and record the edition. Read or search the text for: day(s), night(s), month(s), journey, march, stage, manzil, kos/coss, league, "arrived", "set sail", "departed", and calendar dates. Extract every journey found, not just those inside the prototype region.

**6b. Corridor-led pass.** For each priority corridor (section 8), run the query matrix:
`[place A variants] + [place B variants] + ("days" | "voyage" | "march" | "journey") + [category word]`, in English. Also run Portuguese and French forms for coastal routes ("dias", "jours", "monção"). Follow hits back to the primary text before recording, and grade C if it cannot be traced.

**6c. Snowball.** Mine the notes of the standard secondary works for further primary references: Deloche, Chaudhuri, Pearson, Das Gupta, Prakash, Habib's Atlas, Tibbetts on Ibn Majid, Goitein and Friedman, Margariti, Lambourn, Subrahmanyam, Alam and Subrahmanyam's Indo-Persian Travels.

**6d. Log everything.** Every query and fetch goes in `search_log.csv` (date, pass, query or URL, source, hits, records added, note), so the search can be audited and repeated.

## 7. Source canon (first pass)

Travellers: Ibn Jubayr (1183 to 1185), Marco Polo (1290s), Ibn Battuta (1325 to 1354), Niccolò de' Conti (c.1420 to 1440), Abd al-Razzaq Samarqandi (1442 to 1444), Afanasy Nikitin (1466 to 1472), Ludovico di Varthema (1503 to 1508), Seydi Ali Reis (1554 to 1556), Pyrard de Laval (1602 to 1610), Pietro della Valle (1623 to 1624), Thomas Coryat (1612 to 1617), Thevenot (1666), Fryer (1672 to 1681).
Merchants: Geniza India Book letters (12th c.), Ralph Fitch (1583 to 1591), William Finch (1608 to 1611), Nicholas Withington (1612 to 1616), Peter Mundy (1628 to 1634), Tavernier (1640 to 1667), Hovhannes Joughayetsi (1682 to 1693), English Factory Records.
Navigators and fleets: Zheng He voyages via Ma Huan and Fei Xin (1405 to 1433), Ibn Majid and al-Mahri, Vasco da Gama's roteiro (1497 to 1499), Cabral (1500), Albuquerque's campaigns (1507 to 1515), the Ottoman Indian Ocean fleets (1538, 1552 to 1554), early EIC and VOC voyages (1600 to 1615).
Armies: Malik Kafur's southern campaigns (1309 to 1311), Muhammad bin Tughluq's move to Daulatabad (1327), Timur in India (1398 to 1399), Babur (1525 to 1530), Sher Shah and Humayun (1539 to 1555), Akbar's Gujarat dash (1573) and Kabul march (1581), the Mughal Kandahar campaigns (1649 to 1653), Nadir Shah (1738 to 1739).
Religious: the Jesuit missions to Akbar (Monserrate, 1580 to 1582), Bento de Góis (1602 to 1607), Francis Xavier (1542 to 1552), Ippolito Desideri (1714 to 1716), Gulbadan Begum's hajj (1576 to 1582).
Couriers: Ibn Battuta on the Tughluq post, the Mughal dak, Portuguese and EIC overland expresses.

## 8. Priority corridors (gaps in the current model)

1. Makran and Balochistan: Kech, Gwadar, Kalat, Bolan, Sistan to Kandahar
2. Red Sea interior and Yemen: Jeddah, Mocha, Aden, Zabid, Sana'a, Massawa
3. Hadhramaut and Dhofar to India
4. East Africa to India and Arabia
5. Bay of Bengal crossings: Coromandel, Bengal, Arakan, Pegu, Tenasserim, Aceh, Malacca
6. Deccan interior: Golconda, Bijapur, Masulipatnam, Vijayanagara
7. Persian plateau to the Gulf and Kandahar
8. Ceylon and the Maldives

## 9. Known biases to report with any result

Over-representation of European and elite sources, and of the Portuguese Estado. Survivorship: failed or abandoned voyages go unrecorded. Exceptional speed gets recorded, routine trips do not. Most dated sea voyages fall inside the sailing season, so off-season waiting is under-documented (the model supplies it). Direction asymmetry: record every direction separately, never average two directions.

## 10. Status after pass 1 (3 December 2026)

119 records from 33 sources: 54 merchant, 23 traveller, 17 army, 15 navigator or fleet, 9 religious, 1 courier. Grades: A 30, B 55, C 30, D 4. Fifteen records re-read independently (V1). All matched. One misreading was corrected: Seydi Ali's "Patna" is Patan in Gujarat. Four records fall outside the 1150 to 1750 window and are flagged (Pottinger 1810, Niebuhr 1763). They are kept only because they fill the Makran and Yemen gaps.

Against the model (71 comparable records):
- Land: median attested/model 1.03 (IQR 0.65 to 1.38). The merchant profile holds. Goods caravans run slower (Canning 70 days Surat to Agra). Forced marches run 4 to 5 times faster (Akbar 1573).
- Sea: median 0.71. Short coastal legs are too slow in the model, because handling and port access days dominate. Two season rules are contradicted by dated voyages: Middleton's fleet left Dabhol 5 March 1612 and reached the Red Sea in 29 days (the model's India to Red Sea window closes 15 Feb), and da Gama anchored off Calicut 20 May 1498 (the model closes Malabar ports on 15 May).
- Hill and mountain rates are too slow for Yemen (Jourdain, Aden to Sana'a 15 days against 28) and for Kerman to Bandar Abbas (Abd al-Razzaq, about 10 against 33).

## 11. Queue for pass 2

1. Not yet mined: Ibn Jubayr (Aidhab to Jeddah), Marco Polo (Yule ed.), the rest of Abd al-Razzaq and Nikitin, Coryat and Terry (Foster offsets 600000 onwards), Tavernier on Hormuz to Masulipatnam and Agra to Dhaka, Thevenot, Fryer, Bowrey (Bay of Bengal, Hakluyt 1905), Della Valle, Mundy vol. 2, Manrique, Ma Huan via Rockhill 1915 (T'oung Pao), Babur (Beveridge 1922), Akbarnama vol. 3.
2. Library or archive items: Goitein and Friedman, India Book (sailing times in Geniza letters); Khachikian 1966 on Hovhannes Joughayetsi; VOC dagregisters for intra-Asian voyages; the BL "Abstract of the Routes of Christie and Pottinger" (IOR/L/PS/9/67/3).
3. Pottinger's dated daily stages, Sonmiani to Kalat to Nushki to Kerman (QDL page images), and Grant's 1809 Makran journey.
4. Extract the stage-by-stage coss tables of Finch and Steel and Crowther as one record per day, so stage speeds can be fitted directly.
5. Raise every C record to A or B by checking the cited chronicle (Khusrau via Lal; Akbarnama; Sarkar on Nadir Shah; Mills on the Xia Xiyang dates).

## 12. Status after pass 2 (3 December 2026)

215 records (96 new) from 45 sources and 61 journeys. Categories: merchant 106, traveller 38, army 32, navigator or fleet 21, religious 13, courier 5. Grades: A 86, B 94, C 31, D 4. Verified: V1 21, V0 194. Sixteen records lie outside 1150 to 1750 and stay flagged. Eight are excluded from calibration as superseded, upper bounds, slow caravans or detours (Fitch's 180-boat Ganges convoy among them).

New sources mined: Pottinger 1816 (Bombay to Kerman, daily), Mundy vol. II (Surat to Agra 1630, Agra to Patna and back 1632, Agra to Surat 1633, all daily), Tavernier (Agra to Dhaka 1665 to 1666 daily, Surat to Golconda 1645 and 1653), Withington, Abd al-Razzaq (Vijayanagara to Mangalore, Honawar to Hormuz), Nikitin's return through Persia, Santo Stefano, Babur (Kabul to Agra 1525 to 1526, Agra to Chanderi 1527 to 1528), Malfuzat-i Timuri, Khusrau's Khaza'in al-Futuh, Monserrate's Commentary, Ma Huan and Fei Xin via Rockhill and Phillips, further Ibn Battuta sea legs.

Upgrades: KAF-01 and KAF-03 superseded by A-grade records from Khusrau (KAF-04 to 07). MON-02 superseded by MON-05 from the Commentary. ABR-03 superseded by ABR-04. Still C: AKB, NAD, ZHE, GOE, OTT, EGA, GUL.

V1 corrections: Santo Stefano's Aden to Calicut is 25 days plus 10, so 35, not 10 (SST-04). Withington's Surat to Agra departure is 4 May 1614 in Purchas, which makes 34 days against his own 37. Abd al-Razzaq's 65 days Honawar to Hormuz is confirmed as printed but conflicts with his own Hijri dates (89 days).

Against the model (114 records used):
- Land: median 1.06 (IQR 0.84 to 1.32, n 66). Merchants with carts on the Mughal trunk roads sit at 1.0 to 1.25 in Mundy and Tavernier. The road network is sound.
- Armies split in two. Forced dashes run at a quarter of model time (Akbar 1573). Full armies with baggage and sieges run at 2 to 3.5 times (Babur, Kafur, Timur). One army speed class will not do. The model needs two.
- Season: Mundy took 42 days Agra to Patna in the monsoon and 36 back in November with a detour. The model gives 34.5 and 23. The monsoon penalty points the right way but the dry season road is too fast for laden carts.
- Makran and Baluchistan: Pottinger's small camel party ran at 0.54 to 0.77 of model time. Desert rates are too slow for light parties.
- Sea: median 0.81 (IQR 0.47 to 1.17, n 44). Short coastal legs remain too slow (Ma Huan, Quilon to Cochin a day and a night against 3.6). Fifteenth century dhow voyages with storms or coasting run 2 to 2.6 times the model (Cambay to Hormuz 60 days, Honawar to Hormuz 65).
- Rivers: Tavernier's Ganges legs match the model (1.0 to 1.15, median 1.03 over 4 river records). Kasimbazar to Hughli, 3 days each way, cannot be tested until Kasimbazar becomes a node.

## 13. Queue for pass 3

1. Kerr vol. VI on Project Gutenberg (#13225): the Venetian officer's journal of Suleiman Pasha's 1538 fleet and Castro's journal of Estevao da Gama 1541. Both are dated daily and would raise OTT and EGA to A. Gutenberg refused automated access three times in this pass.
2. Duyvendak 1938 or Mills 1970 for the Qianwen ji dates of the seventh Zheng He voyage (ZHE stays C).
3. Akbarnama vol. III (Beveridge) for Akbar's 1573 Gujarat march (AKB-02). Sarkar, Nadir Shah in India (NAD).
4. Ibn Jubayr, Aidhab to Jeddah (Broadhurst 1952 is not open; the Wright and de Goeje Arabic text is).
5. Della Valle 1623 (Surat, Cambay, Goa, Ikkeri), Fryer, Thevenot, Manrique (Arakan to Dhaka), Bowrey (Bay of Bengal).
6. Remaining V1 targets: MAH-02 ('days (watches)'), SST-06 (stay or sail), MUN OCR-garbled day numerals, TIM-02 against TIM-05.
7. Model changes the comparison now supports: two army speed classes; slower dry-season cart rate; faster desert rate for light camel parties; drop per-leg handling days on short coastal hops; add Kasimbazar, Sialkot, Chanderi, Honawar as nodes.

## 14. Model v2 (3 December 2026)

The register was used to correct and fit the model. Method, results and remaining misfits are in out/calibration_v2/README.md. In brief: two window rules changed on the evidence (HAW-06, GAM-03), sea handling is now charged per boarding, eight new legs and four new places were added, and fourteen parameters were fitted with journeys left out in turn. Within a factor of 1.5 of the attested time: 52% of records in v1, 60% in v2 with each journey left out of its own fit. Corrections to the register made during the fit: ABR-04 to 06 recategorised from courier to traveller (embassy). NIK-07 (mode not stated) and SAF-01 (land then sea) are compared with all modes.
