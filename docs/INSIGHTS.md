# Insights for planners and managers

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
  monthly to every second month in mid-2023 and ordered correspondingly more each time). The pipeline dates every
  change in the anomaly register.
- What it means: a forecast that spreads demand evenly over months is wrong in most months for a
  quarter of the volume. The forecast places orders in the months the customer actually orders.
  Planners should treat a change in a customer's ordering rhythm as a planning event and check it
  with sales.

## 3. The semiconductor shortage cost a third of Electrical Assemblies demand

- From March 2021 to September 2022, Electrical Assemblies customers asked for about 234,300
  units and received about 155,900. About 78,400 units (33.5% of demand) were never shipped,
  worth about $88M at list price.
- The fill rate fell from 0.90 in March 2021 to 0.48 in September 2021 and only returned to 0.90
  in September 2022. Nothing was backordered: the shortfall was lost, not delayed.
- The stockout file does not list every constrained month: 5,830 are listed and 1,925 more
  shortage-window months were constrained but unlisted (`outputs/unconstrained_validation.json`). The unlisted months were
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
- Price increases: early buying happened once, and only as a timing shift. Before the announced 9%
  increase of January 2023, December 2022 demand was 19.1% above a normal December (percent change) and January 2023
  12.9% below, with no net gain over the two months (`outputs/price_effects*.parquet`, same values in `outputs/insights.json` price_pullforward). It came almost
  entirely from Tier-1 distributors and the aftermarket; direct OEM and export customers did not
  move. The six unannounced 2-5% increases left no trace beyond normal month-to-month noise: the
  2024-2026 Decembers together were -1.3% against typical (95% range -4.8% to +2.3%). The coming
  increases are +4.5% (January 2027) and +4.0% (January 2028), so no pull-forward is planned for;
  if a large increase is announced early again, expect distributors and the aftermarket to order
  about 40% more than usual in December (2023: Tier-1 distributors +42%, aftermarket +44%) and
  23-26% less in January (`outputs/price_effects_segments.parquet`, percent change).
- Customer events: the Nexon Motor Group strike in Europe (October-November 2023) cut that
  customer's demand to 0.22 of normal; only part of the lost volume came back in the following
  months. Helios Auto Parts' second Indian
  line (September 2025) lifted its India demand by 18% over the event window (effect ratio 1.18).
- Events with no visible effect on demand: the Red Sea export disruption (0.97), the catalogue
  rebrand, the trade fair and the CRM upgrade. The month a new APAC sales director started shows
  +15%, a single month that is not planned forward.
- COVID-19 hit India hardest (0.46 of normal during lockdown) and Asia Pacific (0.57); Latin
  America showed no visible drop.
- Macro indicators: same-store growth tracks the New Vehicle Orders Index most closely for
  Electrical Assemblies (lag 1, r 0.96), Hydraulic Systems (lag 1, r 0.94) and Thermal Management
  (lag 0, r 0.84), and auto production for Brake & Safety (lag 2, r 0.76); none of these best lags
  holds in the second half of history. Only 4 of 56 family-indicator relationships are stable across 2020-23 and 2023-26,
  and using the projected macro path to adjust the 19-month level made the forecast worse when
  tested. Macro indicators explain the past; they are not reliable for setting next year's level.

## 5. The EV shift

- EV-only SKUs went from nothing in 2019 to 9.9% of demand in 2025; ICE-only SKUs fell 6.2% a year
  (from 24.1% of demand in 2019 to 13.0%); Universal SKUs grew 4.2% a year and hold 77%.
- On the same series, 2023 to 2025: EV +80%, ICE -7.3%, Universal +6.3%.
- EV demand has stopped growing: same-store EV demand fell 3.7% in the 12 months to October 2026.
  The forecast therefore holds existing EV parts at their current level; EV is +4.6% against the
  same months a year earlier (new EV parts still ramping up), ICE -1.9% and Universal +4.2%.
- What the hold does: it lowers EV parts only. EV parts get 275,002 units over 19 months instead of
  284,255; ICE and Universal parts are unchanged, so the family and company totals fall by the same
  9,253 units (`outputs/ev_switch_versions.parquet`). An earlier version kept family totals fixed
  and moved those units onto ICE and Universal parts; it was dropped because pushing ICE and
  Universal parts to their flat level made them less accurate at every backtest origin (D57).
- That hold is a judgement, not a backtested rule (no backtest window had an EV plateau). Without it
  EV would be +8.1% instead of +4.6% against the same months a year earlier (`outputs/ev_switch.json`;
  both versions are in `forecast_full` and in every `outputs/dashboard/monthly_*` table). The call depends on how growth is measured: over 12 months EV
  fell 3.7%, but the last 3 months were 21.7% above the same months a year earlier. If EV same-store
  growth stays above +10% for the next 6 months, switch the hold off.
- Two of the three planned launches are EV parts replacing ICE parts (PMP-020 for PMP-003, PTC-029
  for PTC-005).
- What it means: capacity and procurement for ICE-only parts should be planned down, and EV parts are
  where the forecast is least certain (backtest WAPE 0.340 with a +3.1% bias, against 0.27 for ICE
  and Universal). The EV error changed sign over time: the model under-forecast EV by 15-17% in 2023 while it
  was growing and over-forecast it by 15-32% in the 2024-10 and 2025-03 windows once EV demand flattened. Because
  EV demand has been flat since 2024, the forecast now holds existing EV parts at their recent level
  instead of extending the old growth. EV parts stay on the exception list.

## 6. Accounts lost and products ending

- 16 series stopped ordering in 2025 and show only zero months since (10-19 months), although
  rows are still loaded. In their last 12 months of ordering they took about 1,019 units a month
  together (about 19,400 units over the window). Nothing in the data explains the stops: the same
  customers keep ordering dozens of other parts at flat volumes, no successor part took the volume, and
  no event, stockout or master-data change lines up. No series in the history ever came back after
  six empty months (0 of 107 checks at different points in time; `outputs/experiments/discovery_stats.parquet`), so the median forecast
  is zero; the upper (P90) forecast shows the volume if an account returns. Sales should confirm
  whether these accounts are lost.
- Products at end of life (PMP-003, PTC-005, THM-001): history shows the predecessor selling at
  about 0.58 of its normal level once its successor launches, then nothing after EOL. 156 test rows
  after EOL are zero.
- New products ramp slowly: 16% of their eventual level in the launch month and 79% by month 6.
  Replacements never kept the old part's volume: the successor ended at 0.51-1.69 times the
  predecessor. The planned launches are forecast at 1,546 (PMP-020), 1,399 (PTC-029) and 785
  (THM-012) units in the window, with an upper case about 1.8 times that.

## 7. Where the forecast can be trusted

- Backtested over five rolling 19-month windows, the final forecast's row-level error (WAPE) is
  0.276 against 0.364 for repeating last year and 0.500 for a 12-month average. Its overall bias is
  -0.2%.
- Monthly company totals are within 5.3% on average (WAPE), family-region-month totals within 8.5%,
  and each SKU-region's 19-month total within 13.0%, which is the figure that matters for buying.
  These numbers count only months whose actuals came straight from the raw data.
- Best: North America (0.247), Europe (0.249), Asia Pacific (0.261). Weakest: Middle East & Africa
  (0.352), Latin America (0.303), EV parts (0.340), new launches.
- The 80% ranges contain 80.9% of actual outcomes in the backtest, and between 80% and 82% in every
  backtest window.

## 8. Series that need a human

`outputs/exception_list.parquet` lists 440 series (467 series-reason rows) with the reason and the number behind it: 334 EV
parts (uncertain growth regime), 62 affected by the Orion shutdown, 18 in EOL run-down, 16 lost
accounts, 15 with no clear ordering pattern, 10 whose forecast is far from the last 19 months, 10 new
launches and 2 with very wide ranges (a series can appear under more than one reason).

## 9. Risk in the forecast window (November 2026 - May 2028)

- The forecast is 2.75M units over 19 months (about $2.47B at the assumed prices: 2026 list prices
  plus 4.5% from January 2027 and a further 4.0% from January 2028).
- Level risk: the backtest level error of the anchor ranged from -4.2% to +5.3% by origin, and the
  80% range for the first 12 months of the company total is 1.57M to 1.94M units.
- Orion Driveline's North American shutdown (July-August 2027) is planned at about half its normal
  volume for those two months (about 3,100 units fewer); the range runs from the 2023 Nexon strike
  outcome (a fifth of normal) to no effect at all. Orion's normal July dip is the same as every
  other North American customer's, so nothing in its history shows a shutdown yet.
- Summer shutdowns in 2027 will cut North American demand in July to 0.57 and European demand in
  August to 0.44 of their April-May / October-November level (`outputs/forecast_sanity.json`); capacity and inbound material should be phased accordingly.
