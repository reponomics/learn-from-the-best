export const CHART_ROW_LIMIT = 8

export interface FindingBarSeries {
  label: string;
  value: number | null;
  detail?: string;
  tone?: 'accent' | 'ink' | 'muted';
}

export interface FindingBarRow {
  id: string;
  label: string;
  series: FindingBarSeries[];
}

export interface FindingShareRow {
  id: string;
  label: string;
  count: number | null;
  total: number;
}

export function barWidth(value: number | null, maximum: number): number {
  if (value === null || maximum <= 0) return 0
  return Math.max(0, Math.min(100, value / maximum * 100))
}
