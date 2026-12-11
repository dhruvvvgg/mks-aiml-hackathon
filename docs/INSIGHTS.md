# Insights for planners and managers

Each finding below says what happened, how big it is (number and source file), how confident we are, what to do, and who owns it. Figures come from stored outputs: `outputs/review/plan_*.parquet` and `plan_summary.json` (readable in `docs/generated/PLANNING.md`), `outputs/insights.json` (built by `src/celeris/insights.py`), `outputs/event_effects.parquet`, `outputs/drivers_summary.json`, `docs/generated/BACKTEST.md` and `docs/generated/VALIDATION.md`. Method is in `docs/METHODS.md`; diagnostics are at the end of this file.

Terms used here:

- Demand means unconstrained demand: what customers asked for, not what was shipped (`docs/METHODS.md`, "Target: what we forecast"). Every figure is on that basis unless it says "shipped".
- P10, P50, P90 are the low, middle and high cases. Demand should fall below P10 about one time in ten and above P90 about one time in ten. Quantiles do not add up across rows or months; totals use their own range from `outputs/forecast_hierarchy.parquet`.
- WAPE (weighted absolute percentage error) is the sum of absolute forecast errors divided by the sum of actual demand; lower is better. Row WAPE is WAPE over all rows, a row being one SKU in one region in one month. Company-total monthly WAPE sums the rows per origin and month first, then takes WAPE of those totals. Bias is the forecast total minus the actual total, divided by the actual total; negative means under-forecasting.
- Coverage is the share of actual values that fall inside the 80% range (P10 to P90).
- Value at risk is, for each series, the units at risk times the assumed price, summed over the series listed; it is a ranking measure, not money at stake.
- Seasonal naive is the forecast "same month as last year". The final model's row WAPE is 0.2727 against 0.3641 for seasonal naive on the same 270,713 backtest rows (`outputs/scorecard.parquet`, 'sprint 3 final (ensemble)', which includes the macro level adjustment of D89; it was 0.2758 before it). Both figures are past accuracy from a retrospective backtest (five origins, no untouched holdout), not a promise about the forecast window.
- MEA is Middle East & Africa, one of our six sales regions.
- Confidence is high, medium or low. For the series rows it follows the rule in `outputs/review/plan_actions.parquet`: the worst backtest WAPE of the series' family, intermittency class and, where it applies, EV or launch group (below 0.25 high, below 0.4 medium, otherwise low). For group findings we say what the rating rests on.

## Top 5 decisions for tomorrow

Series-level actions, ranked by value at risk (units at risk times the assumed price). Source: `outputs/review/plan_summary.json` (`top5_decisions_for_tomorrow`), `outputs/review/plan_actions.parquet`.

| Rank | Series | Risk | Units at risk | Value at risk (USD) | Owner | Confidence | Action |
|---|---|---|---|---|---|---|---|
| 1 | PTC-005 / North America | end of life | 1,171 | 2,934,821 | product management | medium | Confirm the last-buy and end-of-life date; plan run-down quantities and the successor ramp together |
| 2 | PTC-005 / India | end of life | 976 | 2,445,615 | product management | medium | Same as above |
| 3 | PMP-019 / Europe | EV growth regime | 1,420 | 2,295,711 | demand planner | medium | Plan on the base; keep the EV decline and recovery scenarios open; review EV order intake monthly |
| 4 | PTC-002 / North America | lost account, reactivation risk | 2,104 | 2,056,190 | sales | medium | Confirm with the customer whether the account is lost; keep P50 at zero and do not buy cover for the P90 case unless sales confirms a restart |
| 5 | PTC-003 / Europe | lost account, reactivation risk | 2,171 | 1,965,299 | sales | medium | Same as above |

Portfolio decisions overlap the rows above and are not part of the ranking (do not add them to the series rows):

| Group | Risk | Units at risk | Value at risk (USD) | Owner | Confidence |
|---|---|---|---|---|---|
| All EV parts (341 series) | EV growth regime (recovery minus decline scenario) | 32,720 | 38,518,937 | demand planner | medium |
| All lost or dormant accounts (16 series) | reactivation risk (P90 units, P50 = 0) | 19,361 | 16,388,515 | sales | low |
| All new launches (10 series) | launch without history (P90 minus P50) | 2,898 | 4,726,281 | product management | low |

The action table has 56 series rows with $52,321,882 of value at risk (after the top-decile multiplier, D62; $53,295,290 before D89). By owner: demand planner $14,532,447, procurement $386,727, product management $14,762,718, sales $22,639,991. Confidence: medium 53 series, low 3 (`plan_actions.parquet`; `docs/generated/PLANNING.md` section 5.1 lists the first 20).

## Planner findings

### 1. EV demand fell over 12 months but rose over the last 3 and 6; the forecast does not hold EV flat, and the hold is a scenario

- What happened: same-store EV demand (the same series, active in both years) fell 3.7% in the 12 months to October 2026 (`outputs/ev_switch.json`). Over the last 12 months against the 12 before, EV demand fell by 4,830 units across 66 SKUs, 41 of them down; the five largest falls add up to 3,502 units (73% of the net fall) and 9 of 12 customers fell, so the decline is broad but concentrated in a few SKUs (`outputs/review/plan_ev_decline_drivers.parquet`). The windows disagree: over 6 months EV is +10.8% and over 3 months +21.7% (each against the same months a year earlier). Earlier history was a ramp: EV-only SKUs went from nothing in 2019 to 9.9% of demand in 2025; on the same series, 2023 to 2025: EV +80%, ICE -7.3%, Universal +6.3%.
- The rule (D64): an EV hold would apply only if 3, 6 and 12-month same-store growth were all below +10%. They are +21.7%, +10.8% and -3.7%, so it does not fire and the forecast carries EV parts at the model level. The rule never fired at any backtest origin (EV grew 40.8% or more on every window before every backtest origin, `outputs/ev_switch.json`), so nothing in the backtest supports a hold, and the two short windows contradict the 12-month signal.
- Size: EV parts in the forecast: 290,623 units over 19 months (rounded point forecasts, `outputs/ev_switch.json`), +10.6% against the prior 19 months (284,750 and +8.3% before D89). The Nov 2026 to Jan 2027 EV forecast is 32.9% above the same months a year earlier (`outputs/review/plan_summary.json`, `forecast_yoy_nov_jan`; 15.5% before D89). The hold is stored as a scenario (`p50_ev_switch_on`): 280,673 units, 9,950 fewer (rounded point forecasts). Five scenarios on P50 sums (`outputs/review/plan_ev_scenarios.parquet`):

| Scenario | EV units, 19 months | Against base | Share of company P50 |
|---|---|---|---|
| Base (the forecast, no hold) | 290,657 | 0 | 10.3% |
| Hold (the old plateau rule applied) | 280,666 | -9,991 | 9.9% |
| Decline (12-month rate continues) | 263,436 | -27,221 | 9.3% |
| Recovery (6-month rate) | 296,156 | +5,500 | 10.5% |
| 3-month path (+21.7% continues) | 320,921 | +30,264 | 11.4% |

  The aggregate EV P90, 329,324 units (EV P50 times the family-level aggregate P90 ratio, D63), is above the recovery total in all 19 months; it contains the 3-month path in total and in 18 of the 19 months (the 3-month path reaches 100.2% of the aggregate P90 in one month). Summed row P90s are not used for this check because row quantiles do not add. The ratio comes from the whole backtest and EV bias swung more than average across origins, so the band may be narrow for EV. The units behind the decline scenario are led by THM-011 (-1,338 against base), ELA-017 (-1,126) and THM-061 (-971).
- Confidence: medium. EV is where the model is least certain: backtest WAPE 0.326 and bias +2.0% for EV parts (0.340 and +3.0% before D89; seasonal naive on EV parts: 0.4448), and the EV error changed sign over time (under-forecast by 14-17% in 2023 while EV was growing, over-forecast by 11-29% at the 2024-10 and 2025-03 origins once it flattened; `outputs/backtest_predictions.parquet`, EV, clean rows). No backtest window contained an EV plateau, so the hold has no backtest support either way.
- Action: plan on the base, treat the hold and decline totals as the downside and the recovery and 3-month totals as the upside for EV capacity, and review EV order intake monthly. The hold would only apply if all three growth windows fell below +10%. Capacity for ICE-only parts should be planned down: ICE-only SKUs fell 6.2% a year (24.1% of demand in 2019, 13.0% now).
- Owner: demand planner.

### 2. Sixteen accounts have stopped ordering; the forecast carries zero for them

- What happened: 16 series (11 lost, 5 dormant; the terms are defined below) stopped ordering in 2025 and show only zero months since (10 to 19 months), although rows are still loaded. Nothing in the data explains the stops: the same customers keep ordering dozens of other parts at flat volumes, no successor part took the volume, and no event, stockout or master-data change lines up.
- Size: P50 is 0 on 304 forecast rows; P90 adds up to 19,361 units, $16,388,515 at the assumed prices (`outputs/review/plan_dormant.parquet`). In their last 12 months of ordering they took about 1,019 units a month together (`outputs/insights.json`). The two largest: PTC-003 / Europe (P90 2,171 units, $1,965,299) and PTC-002 / North America (2,104 units, $2,056,190).
- Definitions: dormant means no order for 6 or more months after a history of orders; lost means silent for 12 or more months, longer than any ordering cycle in the data (the longest is 6 months). The model treats both the same; the line at 12 is a communication choice.
- Confidence: low for the group. No silent series came back in the backtest: 0 of 155 cases for the 16 lost-account series at 3-19 empty months, and 0 of 107 cases across all series after six or more empty months (`outputs/experiments/discovery_stats.parquet`). On the 155 cases the upper 95% bound on the chance that an account resumes is 1 - 0.05^(1/155) = 0.0191, about 2%; on the 107 it is about 3%. The P90 is an "account returns" case, not a probability-weighted forecast.
- Action: sales confirms with each customer whether the account is lost; keep P50 at zero and do not buy cover for the P90 case unless sales confirms a restart.
- Owner: sales.

### 3. Three products reach end of life in 2027; their successors ramp slowly

- What happened: PTC-005 ends in 2027-05, PMP-003 in 2027-08 and THM-001 in 2027-12; their successors PTC-029 (launch 2027-03), PMP-020 (2027-06) and THM-012 (2027-10) are replacements (`outputs/review/plan_summary.json`, SKU master). History shows a predecessor selling at about 0.58 of its normal level once its successor launches (range 0.35 to 0.90 over six past replacements; `outputs/lifecycle_params.json`), and nothing after end of life: 156 test rows are zero, 54 more are in run-down.
- Size: the four largest series-level decisions in this group are PTC-005 in North America (1,171 units, $2,934,821), India (976, $2,445,615), Asia Pacific (745, $1,865,791) and MEA (647, $1,620,457) (`plan_actions.parquet`). Replacements never kept the old part's volume: successor / predecessor ranged from 0.51 to 1.69 across the six pairs.
- Confidence: medium for the run-down rows (worst backtest WAPE of their groups 0.268 to 0.273); the 0.58 is an average of six cases.
- Action: confirm the last-buy and end-of-life date with the supplier and customer, then plan run-down quantities and the successor ramp together rather than separately.
- Owner: product management.

### 4. New launches are the weakest part of the forecast

- What happened: ten new series have no history of their own. The planned launches are forecast at 1,546 (PMP-020), 1,399 (PTC-029) and 785 (THM-012) units in the window (rounded point forecasts), with an upper case about 1.8 times that (`outputs/insights.json`). New products ramp slowly: 16% of their eventual level in the launch month, 46% in month 2, 79% by month 6 and 97% by month 10.
- Size: for all ten launch series the P50 is 3,727 units and the P90 6,626; P90 minus P50 is 2,898 units, $4,726,281 (`plan_actions.parquet`). Launch error is high. On the six past replacements the blended level gave WAPE 0.522 and bias +12.0%; across the six pairs WAPE ranges from 0.312 to 1.089 (`outputs/review/val_launch_pairs.parquet`). For 230 launches that started after a backtest origin, WAPE was 0.648 and bias -7.5%, with a range of 0.605 to 0.754 by origin (`outputs/review/val_launch_headline.parquet`). Seasonal naive has nothing to repeat for a new series, so it cannot be compared here.
- Confidence: low.
- Action: confirm each launch date and first-order timing; plan on the launch-curve band rather than the P50, and compare monthly against the first real orders.
- Owner: product management.

### 5. Orion Driveline's North American shutdown in July and August 2027 is a customer-side demand drop of uncertain depth

- What happened: the events file lists a planned retooling shutdown at Orion's North American plants (EV-062). Orion is the customer, so its orders fall; this is a demand effect, not a supply constraint at Celeris. Orion's normal July dip is the same as every other North American customer's, so nothing in its history shows a shutdown yet. The only single-customer analogue is the 2023 Nexon strike in Europe (0.22 of normal).
- Size: 62 Orion North American series. For July plus August 2027 the base P50 is 2,819 units, 0.471 of normal (2,805 before D89). The what-if range (`outputs/review/plan_orion_whatif.parquet`): no effect 5,982 units (+3,163 against base), three quarters of normal 4,487, base 2,819, the Nexon analogue 1,328 (-1,491), no orders 0. The stored P10 and P90 for the two months together are 835 and 8,194.
- Confidence: low. One historical analogue, and a planned retooling is a different event from a strike.
- Action: ask Orion's buyers for the dates and depth of the shutdown, then set the depth in the what-if; until then plan capacity and inbound material between the analogue and no-effect cases.
- Owner: sales.

### 6. A price-rise announcement could pull December orders forward, but the base forecast assumes none

- What happened: price rises of +4.5% (January 2027) and +4.0% (January 2028) are planned. Early buying has happened once: before the announced 9% increase of January 2023, December 2022 demand was 19.1% above a normal December (percent change) and January 2023 12.9% below, with no net gain over the two months. The six unannounced 2-5% increases left no trace beyond normal month-to-month noise: the 2024-2026 Decembers together were -1.3% against typical (95% range -4.8% to +2.3%). The 2023 effect came from Tier-1 distributors (December +42%, January -23%) and the aftermarket (+44%, -26%); direct OEM and export customers did not move (`outputs/price_effects_segments.parquet`, percent change).
- Size of the scenario (`outputs/review/plan_price_scenario.parquet`): the 2023 channel effects scaled to the size of each rise (4.5/9 and 4.0/9), applied to the December before and the January of each rise, for the two channels where the 2023 effect lay outside the no-effect band. Net change over the four months: aftermarket +2,970 units, Tier-1 distributors +8,557, direct OEM and export 0. The movement is mostly timing: for the 2027 rise, aftermarket December 2026 +4,989 and January 2027 -3,335; Tier-1 distributors +10,338 and -5,518. The scenario is not in the P50 or the ranges.
- Confidence: low. One announced rise in history, and only the aftermarket and Tier-1 channels moved.
- Action: if a large increase is announced early, expect those two channels to order earlier and less after; otherwise plan on the base. Show the scenario next to the base in the what-if view.
- Owner: demand planner.

### 7. Summer shutdowns reshape the year, and they repeat every year

- What happened: North American July demand runs at 0.55 to 0.63 of normal every year (2019 to 2026) and is followed by a 22% to 38% catch-up in August. European August runs at 0.43 to 0.48 of normal, with an 8% to 21% pre-build in July. Lunar New Year cuts Asia Pacific demand to 0.59 to 0.92 of normal, depending on how much of the holiday falls inside the month (`outputs/insights.json`, `summer`).
- Size: the 2027 forecast cuts North American demand in July to 0.56 and European demand in August to 0.42 of their April-May / October-November level (`outputs/forecast_sanity.json`).
- Confidence: high; the pattern is the same in every year of history.
- Action: phase capacity and inbound material for the shutdown months and the catch-up month after them.
- Owner: demand planner.

### 8. Customers order on a timetable, and some changed it

- What happened: 2,297 series are ordered monthly, 296 every second month, and 472 on a three-month pattern (242 once a quarter, 230 "two months on, one off"). Non-monthly patterns carry 25.4% of the last twelve months' volume. 14.8% of observed series-months are zero, and most of those are off-cycle months, not lost demand. In the last 24 months (2024-11 to 2026-10) 25 series changed their cycle; the most affected customers are Vantara Auto (5), Helios Auto Parts (5), Quantum Drive Systems (4), Crestline Manufacturing (3) and Falcon Gulf Motors (2); their forecast P50 is 12,502 units (`outputs/review/plan_insights_detail.parquet`). Over 2019-2026, 90 series changed pattern (for example BSS-008 India moved from monthly to every second month in mid-2023 and ordered correspondingly more each time).
- Size: a forecast that spreads demand evenly over months is wrong in most months for a quarter of the volume. The forecast places orders in the months the customer actually orders; read `expected_order_month` and `p_order` in `forecast_full` when scheduling by month.
- Confidence: medium. Timing is the weakest part of the blended forecast: order-timing balanced accuracy is 0.913 for the final P50 (0.963 for the LightGBM hybrid, 0.920 for the generative model), because averaging two models spreads small values into months without an order (`docs/METHODS.md` section 6c).
- Action: treat a change in a customer's ordering rhythm as a planning event and check it with sales.
- Owner: sales, with the demand planner.

### 9. Shipment history understates Electrical Assemblies demand in the 2021-22 semiconductor shortage

- What happened: from March 2021 to September 2022, Electrical Assemblies (ELA) customers asked for about 234,300 units and received about 155,900. About 78,400 units (33.5% of demand) were never shipped, worth about $88M at list price. The fill rate (shipped divided by requested) fell from 0.90 in March 2021 to 0.48 in September 2021 and only returned to 0.90 in September 2022. Nothing was backordered: the shortfall was lost, not delayed. Other stockouts (logistics, supplier quality, capacity, tooling; 1,516 listed months across all families) lost 26,690 units.
- Size: the stockout file lists 5,830 constrained months and 1,925 more shortage-window months were constrained but unlisted (`outputs/unconstrained_validation.json`). The unlisted months were shipping at the same depressed rate; 23,284 units of unmet demand in those months were estimated with a method that recovered hidden known months to within 8.3% (row WAPE). Reconstructed demand still affects the forecast window slightly: in the last 24 months 409 series have 875 reconstructed months, adding 8,565 units net, 0.25% of demand in the window.
- Confidence: high where the stockout file gives requested units; medium for the estimated months (checked only on hidden semiconductor months of ELA, not on other stockout reasons).
- Action: do not plan from raw shipments for ELA in 2021-22; any plan built on them would under-buy by a third.
- Owner: demand planner.

### 10. Master data is still unreliable in places

- What happened: after repairs, 14 rows keep an unresolved region (609 units), 723 rows have a recovered region over 630 series, and 506 SKUs have 1,792 price-anomaly rows (zero price on a blank or zero line is counted as benign). `outputs/review/plan_insights_detail.parquet`, `docs/generated/PLANNING.md` section 5.5.
- Size: small in units, but the repairs are inferences, not source fixes.
- Confidence: medium; every repair has an audit row and a sensitivity check (treating repaired units as missing moves the 19-month total by -3,709 units, -0.136%, `docs/generated/DATA_EVIDENCE.md` section 2.2).
- Action: fix the master data at source so the repair rules are not needed.
- Owner: ERP data owner.

### 11. Demand has been flat to slightly up; the forecast is above it, and the first months are the part to check

- What happened: demand was 1.33M units in 2019, fell 19.8% in 2020 (COVID), recovered to 1.59M in 2021 and reached 1.71M in 2024 and 1.68M in 2025: +26.1% over 2019. January-October 2026 is 1.7% above the same months of 2025. Revenue grew faster than units (from $817M in 2019 to $1,375M in 2025) because list prices rose every January, by 9.0% in 2023 alone. MEA opened in January 2022 and was 9.3% of 2025 demand.
- Size: the forecast is 2,822,368 units over 19 months, 1,878,924 in the first 12 months, which is +10.3% against the last 12 months of demand (1,704,081; those were -0.6% against the 12 before) (`outputs/review/plan_summary.json`; before the macro level adjustment of D89 it was 2,764,379, 1,747,183 and +2.5%). It is not flat: November 2026 to January 2027 is 23.8% above the same months a year earlier (475,721 units against 384,259; EV +32.9%, ICE +20.4%, Universal +23.3%; `plan_summary.json` `forecast_yoy_nov_jan`; 7.8% before D89). That is the macro multiplier (company coefficient 1.56, D89), which raises P50 about 14-16% in 2026-11..2027-02 (`outputs/review/plan_base_no_macro_by_month.parquet`); the forecast peaks at +26.2% on the same month a year earlier in 2027-03, and no month since 2023 has grown that fast year on year (largest +20.7%, 2024-10; `outputs/forecast_sanity.json`, `outputs/experiments/macro_level/history_yoy.parquet`, D89). Against the same 19 months a year earlier the powertrains are EV +10.6%, ICE +0.6% and Universal +6.3% (`outputs/insights.json`). Revenue at the assumed prices (2026 list prices plus 4.5% from January 2027 and a further 4.0% from January 2028) is $2,532,860,481. The 80% range for the first 12 months is 1,770,628 to 1,993,911 units, but that is the sum of the monthly low and high cases; monthly errors partly offset, so a true 12-month range is narrower. The level error of the final forecast ranged from -3.6% to +3.0% by origin in the backtest (-4.2% to +5.3% before D89; `outputs/backtest_predictions.parquet`, clean rows).
- Confidence: medium. Level is the weak spot of a model built for row-level accuracy (`docs/METHODS.md` section 10).
- Upswing scenario (D66, not in P50): if the trailing 3-month growth of total demand (+13.5% against the same months a year earlier) persisted, halving every 3 months, months 1-6 would reach at least that growth on the same month a year earlier. The scenario adds only the gap above P50, which already carries its own growth; since the macro level adjustment (D89) P50 is above the target in every month 1-6, so it adds 0 units (it added 12,153 units, +0.4%, all in months 1-3, before D89; total P90 covers it in every month). P50 sits below the same month a year earlier in 11 of 19 months, mostly from mid-2027 (8 of 19 before D89): the 232,523-unit gap (year earlier = 2026 demand for months 1-12, the base P50 for months 13+) splits into end of life 9,126, Orion shutdown 3,311, EV parts 20,691, lost accounts 0 (already stopped a year earlier), rest in months 13+ 179,994, and rest in months 1-12 19,401 (flat-level choice -19,221, because P50 now sits above the 2026 level in months 1-12, and 38,622 unexplained). Most of the gap is therefore the macro adjustment itself: months 13+ are compared with a base P50 that D89 raised by 14-16% in 2026-11..2027-02 and lowered by 6-9% in 2028-01..05; level test WAPE 0.064 flat against 0.145 momentum. The same rule at the held-out 2025-03 origin, scored on the final ensemble P50, raised the company-total error over months 1 to 3 from 0.8% to 10.5% of actual demand (signed +0.1% before; 2.3% and +1.0% before D89), so it stays a scenario (`plan_summary.json` `upswing_persists`, `outputs/review/plan_upswing_scenario.parquet`).
- Action: plan volume above the last 12 months (+10.3% over 12 months, about +24% for the first three months; +2.5% and +8% before D89; the first months rest on the macro path, see the stated risk in D89), check the November to January orders first against the upswing scenario, and read the range as a monthly range, not a 12-month one.
- Owner: demand planner.

## P90 demand exposure (this replaces the earlier "procurement plan")

P90 demand exposure is the high-case demand by family, region and month: where demand could land if the high case happens. It is not a procurement plan, and no purchase quantity should be taken from it. Written to `outputs/dashboard/p90_demand_exposure.parquet` (same content as `procurement_plan.parquet`, plus a note column; the old file is kept).

A real plan needs: on-hand and in-transit inventory by SKU and site; supplier lead times by SKU; minimum order quantities and pack sizes; open purchase orders and customer orders; a safety-stock or service-level policy by family; and the unit holding and shortage cost (only the 2:4:9 ratios are assumed here, not read from data).

What the data can say about the choice of P50 against P90 (`outputs/review/plan_money.parquet`, backtest, clean rows, per actual unit): planning on P50 left 0.133 units over and 0.140 under; planning on P90 (after the top-decile multiplier, D62) left 0.471 over and 0.034 under. With shortage costing r times holding, the cost is lower on P50 at r = 2 (0.412 against 0.539) and lower on P90 at r = 4 (0.692 against 0.607) and r = 9 (1.391 against 0.777), from `outputs/scorecard.parquet`; the break-even from the over and under ratios is about r = 3.2. So buying to P90 only pays off if a shortage costs more than about three times holding a unit. The cost units have no currency in the data.

Revenue P90 minus P50 for the whole forecast is $176,961,462 (months summed, which overstates a 19-month range; $278,812,812 before D89); on the 56 exception series it is $52,321,882 of value at risk. Hierarchy P90 minus P50 by family, months summed (units): BSS 70,573, CSS 56,489, ELA 37,890, HYD 45,342, PMP 58,424, PTC 49,960, THM 56,465 (`plan_insights_detail.parquet`).

## How far to trust the forecast

- Backtested over five rolling 19-month windows (clean rows), the final forecast's row-level error is 0.2727 WAPE against 0.3641 for seasonal naive and 0.500 for a 12-month average (0.2758 before D89). Its overall bias is -0.7%; on the two late origins it is +0.6% (-0.2% and +3.2% before D89).
- The final model beats seasonal naive, the order-cycle model and the sprint 2 model at all five origins. It does not beat every candidate: the raw LightGBM model is ahead by 0.0004 at 2023-04 (`outputs/scorecard.parquet`). Since D89 it also beats the generative model alone at 2025-03 (0.2800 against 0.2809; it lost there, 0.2821 against 0.2809, before D89).
- It beats seasonal naive in every volume class and history length. Its 19-month absolute error is higher than seasonal naive's in 1,699 of 14,729 series-origin pairs (11.5%; 15.9% at the latest origin, 2025-03). Those pairs carry 14.8% of all absolute error, and their extra error over seasonal naive is 2.1% of all absolute error (`outputs/review/val_series_vs_snaive.parquet`). Largest volume class A (76.9% of units): WAPE 0.2595 against 0.3429; smallest class C (7.1%): 0.3653 against 0.5194 (`outputs/review/val_segments.parquet`).
- Scored per origin, monthly company totals are within 3.65% (WAPE; 5.43% before D89), family-region-month totals within 7.91%, and each SKU-region's 19-month total within 12.8% (`outputs/scorecard.parquet`, recomputed from `outputs/backtest_predictions.parquet`). The figures 3.3% and 7.4% in `outputs/insights.json` (`backtest_pooled`) sum rows by calendar month across all five origins at once, so errors from overlapping origins cancel; they understate the error and are not used as accuracy figures. These numbers count only months whose actuals came straight from the raw data (97.3% of rows).
- Best regions: North America (0.245), Europe (0.246), Asia Pacific (0.257). Weakest: MEA (0.348), Latin America (0.300), EV parts (0.326), new launches.
- The 80% ranges contain 81.8% of actual outcomes in the backtest, and between 80.6% and 83.0% in every backtest window. Their width is 0.84 of actual units against 1.48 for a naive range from seasonal naive. They were too narrow for the largest rows (the top decile by P50 covered 75.5%); the top-decile multiplier (D62) lifts that to 79.2% in sample and 78.4% leave-one-origin-out (`docs/METHODS.md` section 6e). Treat the P90 of a large SKU-region-month as a likely ceiling, not a safe one.

## Series that need a human

`outputs/exception_list.parquet` lists 442 series (469 series-reason rows; 440 and 467 before D89) with the reason and the number behind it: 334 EV parts (uncertain growth regime), 62 affected by the Orion shutdown, 18 in EOL run-down, 16 lost accounts, 15 with no clear ordering pattern, 12 whose forecast is far from the last 19 months, 10 new launches and 2 with very wide ranges (a series can appear under more than one reason). The 56 series with the largest value at risk are in the action table above.

## Appendix: diagnostics

These explain how the findings were reached. They are not decisions.

### A1. Macro indicators explain the past; the published P50 is conditional on the macro path

- The published P50 is conditional on the macro path in macro_indicators.csv (D89): one indicator, Industrial_Util_Rate_Pct, enters as a monthly multiplier. The forecast without it is kept as the scenario `p50_base_no_macro`. The stated risk is the one in D89 and the README: if the path is not the true driver, the gain does not hold and the published total is about 2.1% high. The bullets below are the sprint 1 diagnostics and tests, kept as history.

- Same-store growth tracks the New Vehicle Orders Index most closely for Electrical Assemblies (lag 1, r 0.96), Hydraulic Systems (lag 1, r 0.94) and Thermal Management (lag 0, r 0.84), and auto production for Brake & Safety (lag 2, r 0.76); none of these best lags holds in the second half of history (ELA and HYD move to a 4-month lag). Only 4 of 56 family-indicator relationships are stable across 2020-23 and 2023-26.
- Sprint 1 test, before D89: using the projected macro path to adjust the 19-month level made the forecast worse when tested (superseded for the P50 level by the macro level adjustment of D89, which uses one indicator, Industrial_Util_Rate_Pct, as a monthly multiplier and is now in the final model; D87 had first rejected it; the interval-widening result below still stands): the macro variants have a WAPE of 19-month family totals 1.82x to 5.91x the flat cycle level over 210 windows (`outputs/level_model_test.parquet`; only the 19-month horizon was tested). Using macro to widen the intervals was also rejected: the fitted strength was zero for both indicators (`outputs/review/plan_macro_interval_test.parquet`). The lead-lag result stays a correlational monitoring signal.
- Data fix: the PMI value for 2023-05 was stored as 4.79, a factor of 10 too small; it was repaired to 47.9 (rule M11, `docs/DATA_QUALITY.md`).

### A2. Zero months and the calendar

- 14.8% of observed series-months are zero. Same-month zeros peak where plants close: Europe in August 1,457 series-months, North America in July 1,289, Latin America in December 935, Asia Pacific in February 809, India in November 744 and MEA in June 454 (`outputs/review/val_zero_calendar.parquet`; `docs/METHODS.md` section 6d). Europe and North America peak at more than three times a normal month; the other four peaks are weaker (1.5x to 2.1x).

### A3. Events with no visible effect, and other customer events

- Customer events: the Nexon Motor Group strike in Europe (October-November 2023) cut that customer's demand to 0.22 of normal; only part of the lost volume came back in the following months. Helios Auto Parts' second Indian line (September 2025) lifted its India demand by 18% over the event window (effect ratio 1.18).
- Events with no visible effect on demand: the Red Sea export disruption (0.97), the catalogue rebrand, the trade fair and the CRM upgrade. The month a new APAC sales director started shows +15%, a single month that is not planned forward.
- COVID-19 hit India hardest (0.46 of normal during lockdown) and Asia Pacific (0.57); Latin America showed no visible drop.

### A4. Models and rules tried and rejected

- A macro level over 19-month family totals (A1; level models) and macro interval widening (A1). The monthly macro level adjustment of D89 is not in this list: it is adopted and is in the final model, conditional on the macro path in macro_indicators.csv.
- Rescaling ICE and Universal parts to their flat level when the EV hold is applied: it kept every family total fixed and only moved 9,769 units from EV parts onto ICE and Universal parts, and it made ICE and Universal parts less accurate at every backtest origin (D57).
- Moving P50 onto the generative model's predicted order months while keeping each series' total: timing improves but row WAPE and the late windows get worse (D55).
- Two-part model, temporal aggregation, TSB / IMAPA, segment-weighted ensembles, extra features, reconciliation and level models (D43-D52); other sprint 2 level and combination work (D35, D37, D41). Details: `docs/DECISIONS.md`.
