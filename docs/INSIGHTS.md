# Insights for planners and managers (first draft)

Every number here is computed by the pipeline: `outputs/insights.json` (built by
`src/celeris/insights.py`), `outputs/event_effects.parquet`, `outputs/drivers_summary.json`,
`docs/generated/BACKTEST.md`. Demand means unconstrained demand (what customers asked for),
not shipments, unless stated.

## 1. What changed over time

- Demand was 1.33M units in 2019, fell 19.8% in 2020 (COVID), recovered to 1.59M in 2021 and
  reached 1.71M in 2024 and 1.68M in 2025: +26.1% over 2019. January-October 2026 is 1.7% above
  the same months of 2025, so the business is flat to slightly up going into the forecast window.
- Revenue grew faster than units (from $817M in 2019 to $1,375M in 2025) because list prices rose
  every January, by 9.0% in 2023 alone.
- Middle East & Africa opened in January 2022 and was 9.3% of 2025 demand.
- What it means: growth now comes from price and from the EV mix, not from volume.

## 2. Customers order on a timetable, and the timetable matters more than the trend

- 2,297 series are ordered monthly, 296 every second month, and 472 on a three-month pattern
  (242 once a quarter, 230 "two months on, one off"). Non-monthly patterns carry 25.4% of the last
  twelve months' volume. 14.8% of all series-months are zero, and most of those are simply
  off-cycle months, not lost demand.
- 90 series changed their ordering pattern during 2019-2026 (for example BSS-008 India moved from
  monthly to every second month in mid-2023 and doubled its order size). The pipeline dates every
  change in the anomaly register.
- What it means: a forecast that spreads demand evenly over months is wrong in most months for a
  quarter of the volume. The forecast places orders in the months the customer actually orders.
  Planners should treat a change in a customer's ordering rhythm as a planning event and check it
  with sales.

## 3. The semiconductor shortage cost a third of Electrical Assemblies demand

- From March 2021 to September 2022, Electrical Assemblies customers asked for about 234,200
  units and received about 155,900. About 78,400 units (33.5% of demand) were never shipped,
  worth about $88M at list price.
- The fill rate fell from 0.90 in March 2021 to 0.48 in September 2021 and only returned to 0.90
  in September 2022. Nothing was backordered: the shortfall was lost, not delayed.
- The stockout file lists only about 69% of the constrained months. The unlisted months were
  shipping at the same depressed rate; 23,284 units of unmet demand in those months were estimated
  with a method that recovered hidden known months to within 8.3% (row WAPE).
- Other stockouts (logistics, supplier quality, capacity, tooling; 1,516 listed months across all
  families) lost 26,690 units.
- What it means: shipment history understates true ELA demand by a third in the shortage window.
  Any plan built on raw shipments would under-buy Electrical Assemblies.

## 4. What drives demand

- Summer shutdowns are the biggest calendar effect. North American July demand runs at 0.55-0.63 of
  normal every year and is followed by a 22-38% catch-up in August. European August runs at
  0.43-0.48 of normal, with a 8-21% pre-build in July. Lunar New Year cuts Asia Pacific demand to
  0.59-0.92 of normal depending on how much of the holiday falls inside the month.
- Price increases: early buying happened once. Before the announced 9% increase of January 2023,
  December 2022 demand was 19.7% above a typical December and January 2023 was 11.1% below.
  Before the 2.0-5.0% increases of the other years, December was within -5.3% to +2.7% of typical.
  The coming increases are +4.5% (January 2027) and +4.0% (January 2028), so no pull-forward is
  planned for; if a large increase is announced early, expect about a fifth of a month's demand to
  move into December.
- Customer events: the Nexon Motor Group strike in Europe (October-November 2023) cut that
  customer's demand to 0.22 of normal, with no catch-up afterwards. Helios Auto Parts' second Indian
  line (September 2025) lifted its India demand by 18% in the first year.
- Events with no visible effect on demand: the Red Sea export disruption (0.97), the catalogue
  rebrand, the trade fair and the CRM upgrade. The month a new APAC sales director started shows
  +15%, a single month that is not planned forward.
- COVID-19 hit India hardest (0.46 of normal during lockdown) and Asia Pacific (0.57); Latin
  America showed no visible drop.
- Macro indicators: same-store growth follows the ISM PMI with a 2-3 month lag for Electrical
  Assemblies and Hydraulic Systems (correlation about 0.9 in both halves of history) and global
  auto production with a 2-month lag for Brake & Safety, Chassis & Structural and Thermal
  Management. Only 4 of 56 family-indicator relationships are stable across 2020-23 and 2023-26,
  and using the projected macro path to adjust the 19-month level made the forecast worse when
  tested. Macro indicators explain the past; they are not reliable for setting next year's level.

## 5. The EV shift

- EV-only SKUs went from nothing in 2019 to 9.9% of demand in 2025; ICE-only SKUs fell 6.2% a year
  (from 24.1% of demand in 2019 to 13.0%); Universal SKUs grew 4.2% a year and hold 77%.
- On the same series, 2023 to 2025: EV +80%, ICE -7.3%, Universal +6.3%.
- The forecast continues this: EV +12.9%, ICE -4.5% and Universal +4.0% against the same months a
  year earlier, with EV at 10.7% of forecast units.
- Two of the three planned launches are EV parts replacing ICE parts (PMP-020 for PMP-003, PTC-029
  for PTC-005).
- What it means: capacity and procurement for ICE-only parts should be planned down, and EV parts are
  where the forecast is least certain (backtest WAPE 0.371 with a +9.4% bias, against 0.273 for ICE
  and Universal).

## 6. Accounts lost and products ending

- 16 series stopped ordering in 2025 and show only zero months since (10-19 months), although
  rows are still loaded. In their last 12 months of ordering they took about 1,019 units a month together. No series in
  the history ever came back after six empty months, so they are forecast at zero. Sales should
  confirm whether these accounts are lost.
- Products at end of life (PMP-003, PTC-005, THM-001): history shows the predecessor selling at
  about 0.58 of its normal level once its successor launches, then nothing after EOL. 156 test rows
  after EOL are zero.
- New products ramp slowly: 16% of their eventual level in the launch month and 79% by month 6.
  The planned launches are forecast at 1,387 (PMP-020), 1,129 (PTC-029) and 735 (THM-012) units in
  the window.

## 7. Where the forecast can be trusted

- Backtested over five rolling 19-month windows, the final forecast's row-level error (WAPE) is
  0.282 against 0.364 for repeating last year and 0.500 for a 12-month average. Its overall bias is
  -0.2%.
- Monthly company totals are within 5.5% on average (WAPE), family-region-month totals within 8.7%,
  and each SKU-region's 19-month total within 13.7%, which is the figure that matters for buying.
- Best: North America (0.252), Europe (0.257), Asia Pacific (0.267). Weakest: Middle East & Africa
  (0.364), Latin America (0.307), EV parts (0.371), new launches.
- The 80% ranges contain 79.7% of actual outcomes in the backtest.

## 8. Series that need a human

`outputs/exception_list.parquet` lists 118 series with the reason and the number behind it: 62
affected by the Orion shutdown, 18 in EOL run-down, 16 lost accounts, 15 with no clear ordering
pattern, 13 with very wide ranges, 11 whose forecast is far from the last 19 months and 10 new
launches (a series can appear under more than one reason).

## 9. Risk in the forecast window (November 2026 - May 2028)

- The forecast is 2.76M units over 19 months (about $2.48B at the assumed prices: 2026 list prices
  plus 4.5% from January 2027 and a further 4.0% from January 2028).
- Level risk: the backtest level error of the anchor ranged from -4.2% to +5.4% by origin, and the
  80% range for the first 12 months of the company total is 1.56M to 1.95M units.
- Orion Driveline's North American shutdown (July-August 2027) removes about 4,500 units against a
  normal July-August.
- Summer shutdowns in July and August 2027 will cut North American and European demand by roughly
  40-55% in those months; capacity and inbound material should be phased accordingly.
