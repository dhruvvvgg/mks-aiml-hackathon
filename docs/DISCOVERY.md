# Discovery

What the data turned out to be, before and while designing the pipeline. Every number below was
computed from the raw files or from pipeline outputs (`outputs/data_quality_report.json`,
`outputs/anomaly_register.parquet`, `outputs/unconstrained_validation.json`,
`outputs/event_effects.parquet`, `outputs/leadlag_table.parquet`, `outputs/drivers_summary.json`).
Where my evidence disagreed with the first-pass notes in the build spec, the evidence won and
the disagreement is listed in section 9.

## 1. Grain and keys

- After keeping the latest load of each Record_ID, there is exactly one row per
  (Date, SKU_ID, Region). Using the Year/Month columns instead of Date would create false
  collisions, which is independent confirmation that Date is the right period.
- Every (SKU, Region) series has one sales channel for its whole life. 3,060 of 3,083 series
  have one customer; 23 switch customer once (never concurrently).
- Customers are region-bound: Atlas Mideast Components, Falcon Gulf Motors and Kestrel Mobility
  sell only in Middle East & Africa and are the only MEA customers. This is what makes most
  blank regions recoverable.
- test.csv: 58,219 rows, 3,068 series, 1 customer and channel per series, always equal to the
  last train customer and channel. 10 series (117 rows) have no history: the three planned
  launches PMP-020, PTC-029, THM-012.

## 2. Five separate numeric error mechanisms

The numeric fields carry distinct, mechanically recognisable errors. Each one has a different
signature, which is why they can be repaired rather than dropped:

| Mechanism | Signature | Rows |
|---|---|---|
| Units x10 / x100 | units / (revenue / price) = 10 or 100; often typed with a thousands separator | 293 / 75 |
| Price x100 | price = 100 x SKU list price, revenue still at the true price | 614 |
| Price x10 and units /10, revenue right | India, Jul-Dec 2021 only, 78 SKUs; invisible to a revenue check | 385 |
| Revenue x10 | units and price right | 425 |
| Revenue digit transposition / dropped digit | adjacent digits swapped, or one digit missing | 198 / 5 |

The India 2021 case was found only by combining sources: the price looked x10 against the
SKU-year price, and the stockout file's `Shipped_Units` was exactly 10x train units for the same
rows. Units had been stored at 1/10 precision (for example ELA-014, India, 2021-07: recorded 2, stockout file shipped 18), so x10 repair is exact
only to the nearest ten units; where the stockout file lists the month, `Shipped_Units` replaces it.

## 3. Prices are a clean schedule

- One price per SKU per calendar year, identical across regions and channels, changing on
  1 January. Announced list-price increases (events file): 2020 +2.0%, 2021 +2.5%, 2022 +5.0%,
  2023 +9.0%, 2024 +4.5%, 2025 +3.7%, 2026 +3.7%. The median SKU price change in
  `price_reference.parquet` follows them: +1.8%, +2.3%, +4.9%, +8.9% (against the pre-surcharge
  2022 price), +4.4%, +3.7%, +3.7%.
- The Jul-Dec 2022 surcharge is exactly x1.0600 on 547 of the 598 SKUs that have a second-half 2022 price (the other 51 kept the 2022 price), and it was not removed in
  January 2023: the 2023 price is about 9% above the pre-surcharge 2022 price, so the surcharge
  was folded into the new list price.
- Europe Direct OEM Jan-Mar 2022 carries price x0.89 on 498 rows. Business rule 4 says prices
  are the same in every region apart from listed surcharges, and no event lists a discount, so
  this is treated as a price error (units are unaffected).
- Every zero-unit row has price 0 and revenue 0. 295 rows have units > 0 with price 0 and
  revenue 0; units are kept and the list price is restored.

## 4. Order timing is the dominant structure (rule 6, quantified)

- Customers order on near-perfect periodic patterns. On the latest regime per series:
  monthly 2,297 series; every 2nd month 296; every 3rd month (one slot) 242; two months on,
  one off (period 3, two slots) 230; other 18. 15 regimes fit no pattern
  (`outputs/order_cycles.parquet`).
- Order size scales with the cycle: a customer moving from monthly to bimonthly orders about
  twice as much per order (example BSS-008 India, monthly until 2023-06, bimonthly from 2023-07).
- 125 ordering-cycle changes (in 90 series) are dated in the anomaly register. It holds 0 "ordering
  phase shift" entries: an earlier version listed 234, but every one had the same cycle and the same
  order slots in both regimes, so they were re-detections of one regime, not shifts
  (`outputs/anomaly_register.parquet`, `anomalies.register_cycles`, `tests/test_anomaly_register.py`).
- Seasonal naive beats the 12-month moving average by about 14 WAPE points (0.364 against 0.500,
  `docs/generated/BACKTEST.md`) precisely
  because it copies last year's order slots. An explicit cycle model does better still
  (see docs/METHODS.md).

## 5. Missing rows, zeros and the ERP migration

- Zero months (14.7% of panel rows and of months with a known value) are real "no order" months, mostly off-slot months of
  bimonthly and quarterly customers.
- Inside series lifetimes there were empty slots before region recovery; 723 of them were
  filled by recovering the blank Region of a row (unique series of that SKU, customer and channel
  with a hole that month); 14 blank-region rows stay unresolved.
- The Latin America ERP migration (EV-033, Mar-May 2023) shows up mostly as rows with blank
  values, not as missing rows: of the 383 months classified `erp_gap` in the demand panel, 379 have
  a raw row and 4 have none (`data/clean/demand_panel.parquet`). They are never treated as zero.
- 26 months listed in the stockout file have no train row at all: direct evidence of lost rows.
  They are rebuilt from `Shipped_Units`.
- 16 series stop ordering in 2025 and show only zeros for the last 10-19 months while rows are
  still loaded: lost accounts. All 16 are in test.csv, where a naive model would forecast
  positive demand.
- The 25 train series absent from test are exactly the series of the 6 discontinued SKUs, each
  ending in its EOL month.

## 6. Stockouts and unconstrained demand

- In the stockout file, `Lost = Requested + Carried_In - Shipped - Backordered` holds on every
  row and `Carried_In(t) = Backordered(t-1)` on all 3,108 consecutive pairs. `Fill_Rate_Pct` is
  not an identity (5,470 rows differ from Shipped / (Requested + Carried_In)); it is recomputed.
- The semiconductor shortage (EV-019, Electrical Assemblies, 2021-03 to 2022-09) has no
  backorders: unmet demand was lost. The month fill rate falls from 0.90 (2021-03) to 0.48
  (2021-09), stays near 0.50 to early 2022 and recovers to 0.90 (2022-09).
- The file lists 69% of ELA series-months in the window, apparently at random. Unlisted months
  ship at the same depressed ratio to their pre-shortage level as listed months (for series with
  15+ months and a mean of 5+ units in 2019-07..2021-02, shipped / that mean in 2021-11 was about
  the same for listed and unlisted months; exploratory check, figure not stored, see docs/DECISIONS.md D12), so
  they are constrained too and must be corrected.
- Correction method chosen by hiding listed months (series-grouped 5-fold): month fill rate
  times a shrunk per-series factor recovers hidden `Requested_Units` with row WAPE 0.083 and
  bias +0.06%, against 0.338 / -33.8% without correction.
- Backorders: a backorder is shipped (and recorded) in the next month. When that next month is
  not itself listed, its units double count last month's demand; 1,048 such months were
  adjusted, removing 13,321 units.
- Lost demand: 81,827 units never shipped in listed months plus 23,284 estimated in unlisted
  shortage months.

## 7. Calendar events: which ones move demand

Measured as affected demand relative to the 2-4 months either side, divided by the same ratio
for an unaffected control (`outputs/event_effects.parquet`; 1.00 = no effect):

- North America July retooling: 0.55-0.63 every year, then a +22% to +38% catch-up in August.
- Europe August shutdown: 0.43-0.48 every year, with a +8% to +21% pre-build in July.
- Asia Pacific Lunar New Year: 0.62-0.70 when the holiday sits inside February; weaker when it
  straddles January and February (2025: 0.92). The effect follows holiday days in the month,
  so the forecast uses actual dates.
- Middle East & Africa Ramadan: 0.72-0.94, noisy (short MEA history).
- Nexon Motor Group Europe strike (EV-038): 0.22 during Oct-Nov 2023, no rebound (0.92 after).
  This is the only historical analogue for the planned Orion Driveline shutdown in 2027.
- Helios Auto Parts India second line (EV-052): +18% in the event month (ratio 1.18), a permanent step.
- COVID-19: India 0.46, Asia Pacific 0.57, Europe 0.79, North America 0.79, Latin America 1.01
  (no visible effect).
- No visible effect: Red Sea export disruption (0.97), catalogue rebrand, trade fair, CRM
  upgrade, dealer conference. The month a new APAC sales director was appointed (EV-035) shows
  +15%; it is kept as recorded and not modelled, since one month gives no basis for a lasting effect.
- Price increases: December demand is +19.1% (percent change) above the normal December only before the
  announced 9% increase of 2023 (with January -12.9%). Before the 2.0-5.0% increases the
  December excess is within -6.6% to +2.7%. The forecast window has +4.5% (2027) and +4.0% (2028):
  no early-buying uplift is expected from the evidence.

## 8. Macro indicators and the EV shift

- Indicator repairs: duplicated 2022-06 (two different rows; the one closer to neighbours is
  kept), ISM PMI 2023-05 4.79 -> 47.9, Auto_Production_YoY_Pct for all of 2019 stored as a
  fraction (x100), five single blanks interpolated. The file already contains projected values
  for the forecast window.
- Same-store year-over-year demand growth tracks the indicators strongly. The leading indicator
  differs by family: the New Vehicle Orders Index leads Electrical Assemblies and Hydraulic
  Systems by 1 month (r 0.96 / 0.94) and Thermal Management at lag 0 (r 0.84); auto production
  leads Brake & Safety by 2 months (r 0.76). These best lags shift in the second half of history. Best-lag choices at 10-12 months are base effects of the 2020-21
  collapse and rebound, not real leads. Only 4 of 56 family-indicator pairs keep a significant,
  same-sign correlation with a lag shift of at most 2 months between 2020-23 and 2023-26.
- EV shift: EV-only SKUs grew from 36 units (2019) to about 166,500 (2025), 10% of demand;
  ICE-only demand fell 6.2% a year (24% share in 2019, 13% in 2025); Universal SKUs grew 4.2%
  a year and hold about 77%.

## 9. Where the evidence disagreed with the first-pass notes

- The Month column, not Date, is wrong in the 246 off-by-one rows (load month = Date + 1 in all
  of them), and Date's year is wrong in the 30 '2062' rows (Year column and load month say 2026).
- The 491 negative units are not returns: they sit on the customer's
  normal order slots with normal size (exploratory check, not stored).
  They are sign errors and are flipped.
- The 'x0.1' ratio group is units stored at 1/10 with price x10 (India 2021, 385 rows, rule T13); revenue x10 is a separate group.
- The LatAm ERP gap is mostly blank values, not missing rows.
- The 0.95 fuzzy-match floor holds: 220 customer spellings map to 12 names with the closest
  runner-up at least 44 points behind.
- Successor launches do not conserve the predecessor's volume (successor mean in months 6-17 after
  launch / predecessor mean in the 12 months before, summed over regions, ranged 0.51-1.69 across
  the six past replacements), and customers mostly do not carry over. Launch shapes are learned, but the level transfer is uncertain.

## 10. Generator rules (sprint 3)

A study of the data as a generator (`src/celeris/generative.py` docstring; scratch evidence in the
sprint 3 experiment notes) found these regularities, now modelled explicitly:

- **Order slots are deterministic.** Expected slots from the (period, mask) pattern carry an order
  about 97% of the time; other months almost never do.
- **Closure months.** 724 of 2,297 monthly series have the same calendar month at zero in at least
  80% of years, among series with at least 4 years observed (`outputs/experiments/discovery_stats.parquet`). The month depends on region: Europe August, North America July,
  and a few fixed months in the other regions. The following month carries a catch-up (for North America July closures, +22% to +38% in August, section 7).
  This is what the regional "holiday effects" in section 7 measure: not every customer dips, a third
  close completely.
- **Order size scales with the months an order covers.** Monthly-equivalent volume is the same for
  monthly, bimonthly and quarterly customers.
- **Noise is multiplicative and close to independent month to month**, with more relative noise at
  low volumes.
- **Levels are near-stationary around a common path**, so a 24-month level window beats 12 months.
- **EV and ICE.** EV demand grew with launches and then plateaued from 2024 (EV same-store growth over
  the 12 months to 2026-10: -3.7%); ICE declines a few percent a year.
