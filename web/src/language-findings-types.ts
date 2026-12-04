import type { AnalysisTiming } from './provenance'
import type { FindingLevel } from './findings-types'

export type LanguageGrouping = 'highest' | 'cumulative'
export interface LanguageCohort { projects: number; reported: number; unknown: number; none: number; labels: number }
export interface LanguageCount { projects: number; percent: number | null; rank: number | null }
export interface LanguageRow { id: string; label: string; levels: Record<FindingLevel, LanguageCount> }
export interface LanguageFindingsResult {
  snapshot: AnalysisTiming & { sha256: string; acquired_at: string; projects: number; generation?: string };
  grouping: LanguageGrouping;
  cohorts: Record<FindingLevel, LanguageCohort>;
  languages: LanguageRow[];
}
export interface LanguageSelection { id: string; label: string; level: FindingLevel }
export interface LanguageProject {
  id: number; name: string | null; raw: string | null;
  languages: { id: string; label: string }[]; annotations: string[];
  source_url: string; repo_url: string | null;
}
export interface LanguageProjectPage {
  projects: LanguageProject[]; total: number; has_more: boolean; next_after: number;
  snapshot?: { sha256: string; generation?: string };
}
