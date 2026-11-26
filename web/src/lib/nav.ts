import {
  Activity,
  BookOpen,
  ChartColumn,
  Clock,
  Download,
  House,
  ListChecks,
  PackageX,
  ShieldAlert,
  SlidersHorizontal,
  Stethoscope,
  Waves,
  Layers,
  Search,
  type LucideIcon,
} from 'lucide-react';

export interface NavItem {
  href: string;
  label: string;
  title: string;
  icon: LucideIcon;
}
export interface NavSection {
  id: string;
  label: string;
  items: NavItem[];
}

/** Information architecture from the spec, section 4: four sections plus the glossary. */
export const NAV_SECTIONS: NavSection[] = [
  {
    id: 'today',
    label: 'Today',
    items: [{ href: '/', label: 'Today', title: 'Today', icon: House }],
  },
  {
    id: 'history',
    label: 'History',
    items: [
      { href: '/history/data-health/', label: 'Data health', title: 'Data health', icon: Stethoscope },
      { href: '/history/demand-explorer/', label: 'Demand explorer', title: 'Demand explorer', icon: Search },
      { href: '/history/anomalies/', label: 'Anomaly monitor', title: 'Anomaly monitor', icon: Activity },
      { href: '/history/stockouts/', label: 'Stockouts and lost sales', title: 'Stockouts and lost sales', icon: PackageX },
      { href: '/history/lifecycle/', label: 'Lifecycle (history)', title: 'Lifecycle: history side', icon: Clock },
    ],
  },
  {
    id: 'forecast',
    label: 'Forecast',
    items: [
      { href: '/forecast/accuracy/', label: 'Forecast and accuracy', title: 'Forecast and accuracy', icon: ChartColumn },
      { href: '/forecast/lifecycle/', label: 'Lifecycle (forecast)', title: 'Lifecycle: forecast side', icon: Layers },
      { href: '/forecast/p90-exposure/', label: 'P90 demand exposure', title: 'P90 demand exposure', icon: ShieldAlert },
      { href: '/forecast/what-if/', label: 'What-if and scenarios', title: 'What-if and scenarios', icon: SlidersHorizontal },
      { href: '/forecast/macro/', label: 'Macro lead and lag', title: 'Macro lead and lag', icon: Waves },
    ],
  },
  {
    id: 'act',
    label: 'Act',
    items: [
      { href: '/act/exceptions/', label: 'Exception list', title: 'Exception list', icon: ListChecks },
      { href: '/act/download/', label: 'Data download', title: 'Data download', icon: Download },
    ],
  },
  {
    id: 'help',
    label: 'Help',
    items: [{ href: '/glossary/', label: 'Glossary', title: 'Glossary', icon: BookOpen }],
  },
];

export const ALL_NAV_ITEMS = NAV_SECTIONS.flatMap((s) => s.items);

export function isActive(pathname: string, href: string): boolean {
  const clean = (p: string) => (p.length > 1 ? p.replace(/\/+$/, '') : p);
  return clean(pathname) === clean(href);
}

export function findNavItem(pathname: string): NavItem | undefined {
  return ALL_NAV_ITEMS.find((i) => isActive(pathname, i.href));
}

