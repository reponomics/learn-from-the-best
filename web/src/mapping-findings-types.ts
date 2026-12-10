import type { StudySnapshot } from './study-refresh'

export type MappingStatus = 'Met' | 'Unmet' | 'N/A' | '?'
export type MappingOutcome = 'agree' | 'disagree' | 'missing_target' | 'all'
export interface MappingSelection { population: 'baseline' | 'all'; confidence: number; reuse: 'all' | 'unmarked' }
export interface MappingCriterion {
  id: string; label: string; description: string; met_url_required?: boolean; levels: string[];
  wording?: { level: string; description: string; met_url_required?: boolean }[];
}
export interface MappingRule { source_status: MappingStatus; target_status: MappingStatus; confidence: number }
export interface MappingCounts {
  population: number; marked_excluded: number; no_source: number; skipped: number;
  missing_target: number; comparable: number; agree: number; disagree: number; marked: number;
}
export interface MappingPair {
  id: string; source: MappingCriterion; target: MappingCriterion; rules: MappingRule[];
  counts: MappingCounts; agreement_percent: number | null; disagreement_percent: number | null;
}
export interface MappingSnapshot extends StudySnapshot { acquired_at: string; projects: number; mapping_revision: string }
export interface MappingResult {
  snapshot: MappingSnapshot; selection: MappingSelection;
  population: { all: number; baseline: number; selected: number }; pairs: MappingPair[];
}
export interface MappingMatrix { statuses: MappingStatus[]; cells: number[][] }
export interface MappingPairResult {
  snapshot: MappingSnapshot; selection: MappingSelection;
  pair: MappingPair & { matrix: MappingMatrix };
}
export interface MappingFilter { outcome: MappingOutcome; source_status?: MappingStatus; target_status?: MappingStatus }
export interface MappingProject {
  id: number; name: string | null; repo_url: string | null; source_url: string;
  source: { status: MappingStatus; text: string | null }; target: { status: MappingStatus; text: string | null };
  expected: MappingStatus | null; confidence: number | null; outcome: string; marked: boolean;
}
export interface MappingProjectPage {
  projects: MappingProject[]; total: number; has_more: boolean; next_after: number; snapshot: MappingSnapshot;
}
