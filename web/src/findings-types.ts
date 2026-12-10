import type { AnalysisTiming } from './provenance'
import type { CriterionRuleMetadata } from './criterion-rules'
import type { BaselineLevel } from './types'
export type FindingLevel = 'passing' | 'silver' | 'gold'
export type HurdleLevel = FindingLevel | BaselineLevel
export type HurdleStudy = 'requirements' | 'baseline-requirements'
export type FindingStudy = HurdleStudy | 'languages' | 'mappings' | 'coupling' | 'mentions' | 'missing-urls'
export type FindingPage = 'overview' | FindingStudy
export type FindingMode = 'remaining' | 'percentage'
export interface FindingSelection { level: HurdleLevel; mode: FindingMode; value: number }
export interface FindingRow {
  criterion: string; description: string; projects: number; percent_of_cohort: number | null;
  sole_remaining: number; reasons: Record<string, number>;
  rules?: CriterionRuleMetadata;
}
export interface FindingsResult {
  snapshot: AnalysisTiming & { sha256: string; acquired_at: string; projects: number; catalog_revision: string; generation?: string };
  cohort: FindingSelection & {
    denominator: number; candidates: number; prerequisite_excluded: number;
    score_mismatch_excluded: number; criteria_count: number;
  };
  ranking: FindingRow[];
}
export interface FindingProject {
  id: number; name: string | null; repo_url: string | null; percentage: number;
  remaining: number; reason: string; status: string; text: string | null;
  created_at: string | null; source_url: string;
}
export interface FindingProjectPage {
  projects: FindingProject[]; total: number; has_more: boolean; next_after: number;
  snapshot?: { sha256: string; generation?: string };
}
