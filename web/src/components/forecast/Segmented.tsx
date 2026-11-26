'use client';

import { Segmented as UiSegmented } from '@/components/ui/segmented';

interface SegmentedProps<T extends string> {
  label: string;
  value: T;
  options: Array<{ value: T; label: string }>;
  onChange: (v: T) => void;
  className?: string;
}

/** One choice of a few views: the shared sliding-pill control (ui/segmented). Kept under this name for the forecast and act pages. */
export function Segmented<T extends string>(props: SegmentedProps<T>) {
  return <UiSegmented<T> {...props} />;
}
