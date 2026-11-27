export interface GlossaryEntry {
  term: string;
  definition: string;
}

/** Plain-words definitions. No figures belong here: numbers on screen come from the data files. */
export const GLOSSARY: GlossaryEntry[] = [
  {
    term: 'P10, P50 and P90',
    // check-numbers: allow wording fixed by spec section 6
    definition: 'P50 is our central estimate; in 8 of 10 months actual demand should land between P10 and P90.',
  },
  {
    term: 'Forecast interval (P10 to P90 band)',
    definition:
      'The shaded range between the low case (P10) and the high case (P90). A wide band means the month is hard to call; a narrow band means we expect little surprise.',
  },
  {
    term: 'Interval coverage',
    definition:
      'How often real demand landed inside the P10 to P90 band when we checked past forecasts. Good coverage means the band is honest about the uncertainty.',
  },
  {
    term: 'WAPE',
    definition:
      'Weighted absolute percentage error. Add up how far each forecast missed, in units, and divide by total actual demand. Lower is better, and it is not thrown off by small series the way a plain average of percentages is.',
  },
  {
    term: 'Bias',
    definition:
      'Whether forecasts run high or low on average: forecast total minus actual total, divided by actual total. Negative means we under-forecast, positive means we over-forecast.',
  },
  {
    term: 'Seasonal naive',
    definition:
      'The simplest sensible forecast: the same month one year earlier. We always quote our accuracy next to it, so you can see how much the model adds.',
  },
  {
    term: 'Backtest',
    definition:
      'A rehearsal on the past. We pretend it is an earlier date, forecast forward using only what was known then, and compare with what really happened. Backtest results say how far to trust the future forecast; they are not the future forecast.',
  },
  {
    term: 'Origin',
    definition:
      'The date a forecast is made from. A backtest uses several origins, so accuracy is checked in different years and not only once.',
  },
  {
    term: 'Horizon',
    definition: 'How many months ahead a forecast looks. Accuracy usually gets worse the further out we go.',
  },
  {
    term: 'Recorded shipments',
    definition:
      'What left the plant, as written in the shipment files. It is not always what customers wanted, because stockouts cut shipments short.',
  },
  {
    term: 'Unconstrained demand',
    definition:
      'What customers would have bought if we had always had stock. We rebuild it from shipments, stockout months, backorders and revenue, and we mark where it is reconstructed rather than recorded.',
  },
  {
    term: 'Reconstructed demand',
    definition:
      'A month where the recorded number was wrong or incomplete and we rebuilt it from other evidence. The data health page lists what was corrected and what is still uncertain.',
  },
  {
    term: 'Lost sales and backorders',
    definition:
      'Lost sales are our estimate of demand we could not serve. Confirmed backorders are orders that were actually placed and filled later. They are kept apart because one is an estimate and the other is a record.',
  },
  {
    term: 'Series',
    definition: 'One product in one region: its monthly history and forecast. The context strip in the top bar shows how many series sit behind the current view.',
  },
  {
    term: 'Reliability flag',
    definition:
      'A warning that the current filters leave too little data for a firm reading. When it shows, the one-line insight is hidden and the charts should be read as indicative.',
  },
  {
    term: 'Anomaly',
    definition:
      'A point that looks unusual. Some are data errors we corrected; others are real demand events such as a one-off order. The monitor says which, and what we did about it.',
  },
  {
    term: 'Zero month',
    definition: 'A month with no demand recorded. For slow or lumpy products this is normal; for a steady seller it is a warning sign.',
  },
  {
    term: 'Lifecycle: launch and end of life',
    definition:
      'A launch is a new product ramping up, often replacing an older one. End of life is a product running down to zero. Both have little history, so forecasts there are the least certain.',
  },
  {
    term: 'Value at risk',
    definition:
      'The revenue we could miss if demand lands on the high side and supply falls short, or if a run-down is not planned for. It is a size-of-the-problem measure, not a prediction of loss.',
  },
  {
    term: 'P90 demand exposure',
    definition:
      'What it would take to cover the high case. It is not a procurement plan: a real plan also needs inventory on hand, supplier lead times and minimum order quantities, which are not in this data.',
  },
  {
    term: 'Scenario',
    definition:
      'A stored what-if. Each one changes a single named assumption and shows the effect on units. The base forecast does not change.',
  },
  {
    term: 'Macro lead and lag',
    definition:
      'How an outside indicator moves before or after our demand. It is a correlation used for monitoring, not a cause, and it is not part of the forecast level.',
  },
  {
    term: 'Comparable and not comparable',
    definition:
      'Totals in dollars are not comparable across years when prices changed. The data notes in the top bar warn when a view mixes such years; units do not have this problem.',
  },
];
