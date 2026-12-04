export interface AnalysisTiming {
  acquired_at?: string;
  acquisition_started_at?: string;
  acquisition_completed_at?: string;
  analysis_started_at?: string;
  analysis_completed_at?: string;
}

export function timestampValue(value: string | undefined): string | undefined {
  if (!value || !/(?:Z|[+-]\d{2}:\d{2})$/i.test(value)) return undefined
  const date = new Date(value)
  return Number.isFinite(date.getTime()) ? date.toISOString() : undefined
}

export function timestampLabel(value: string | undefined, seconds = true): string {
  const timestamp = timestampValue(value)
  if (!timestamp) return 'Not recorded'
  return `${new Date(timestamp).toLocaleString('en-GB', { day: 'numeric', month: 'short', year: 'numeric', hour: '2-digit', minute: '2-digit', second: seconds ? '2-digit' : undefined, timeZone: 'UTC' })} UTC`
}
