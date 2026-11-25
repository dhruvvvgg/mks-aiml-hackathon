/** The 14 routes of the app (nav order). */
export const PAGES: { slug: string; path: string; title: string }[] = [
  { slug: 'today', path: '/', title: 'Today' },
  { slug: 'history-data-health', path: '/history/data-health/', title: 'Data health' },
  { slug: 'history-demand-explorer', path: '/history/demand-explorer/', title: 'Demand explorer' },
  { slug: 'history-anomalies', path: '/history/anomalies/', title: 'Anomaly monitor' },
  { slug: 'history-stockouts', path: '/history/stockouts/', title: 'Stockouts and lost sales' },
  { slug: 'history-lifecycle', path: '/history/lifecycle/', title: 'Lifecycle' },
  { slug: 'forecast-accuracy', path: '/forecast/accuracy/', title: 'Forecast and accuracy' },
  { slug: 'forecast-lifecycle', path: '/forecast/lifecycle/', title: 'Lifecycle' },
  { slug: 'forecast-p90-exposure', path: '/forecast/p90-exposure/', title: 'P90 demand exposure' },
  { slug: 'forecast-what-if', path: '/forecast/what-if/', title: 'What-if and scenarios' },
  { slug: 'forecast-macro', path: '/forecast/macro/', title: 'Macro lead and lag' },
  { slug: 'act-exceptions', path: '/act/exceptions/', title: 'Exception list' },
  { slug: 'act-download', path: '/act/download/', title: 'Data download' },
  { slug: 'glossary', path: '/glossary/', title: 'Glossary' },
];
export const NAV_ITEMS = PAGES;
