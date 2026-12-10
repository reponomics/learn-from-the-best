import type { StudySnapshot } from './study-refresh'

export type CouplingStatus = 'Met' | 'Unmet' | 'N/A' | '?'
export interface CouplingSelection {
  population: 'all' | 'badge' | 'in-progress'; track: 'all' | 'metal' | 'baseline';
  scope: 'all' | 'within-level' | 'cross-level' | 'cross-track';
  reuse: 'all' | 'unmarked';
  min_n: number; min_state: number; sort: 'phi' | 'inverse' | 'agreement' | 'support'; q: string;
}
export interface CouplingCriterion {
  id: string; label: string; description: string; met_url_required?: boolean; levels: string[]; track: 'metal' | 'baseline';
  aliases?: string[]; wording?: { level: string; description: string; met_url_required?: boolean }[];
}
export interface CouplingSnapshot extends StudySnapshot { acquired_at: string; projects: number }
export interface CouplingPair {
  id: string; a: string; b: string; n: number; cells: number[]; phi: number | null; agreement_percent: number | null; minority: number; marked?: number;
  conditional: { b_met_given_a_met: number | null; b_unmet_given_a_unmet: number | null; a_met_given_b_met: number | null; a_unmet_given_b_unmet: number | null };
}
export interface CouplingPopulation { all: number; badge: number; in_progress: number; selected: number }
export interface CouplingResult {
  snapshot: CouplingSnapshot; selection: CouplingSelection & { limit: number | 'all' };
  population: CouplingPopulation; criteria: CouplingCriterion[]; total_pairs: number; eligible_pairs: number;
  pairs: CouplingPair[]; limit: number | 'all';
}
export interface CouplingDetail {
  snapshot: CouplingSnapshot; selection: CouplingSelection;
  pair: CouplingPair & { a_definition: CouplingCriterion; b_definition: CouplingCriterion; population: number; excluded: number;
    matrix: { statuses: CouplingStatus[]; cells: number[][] } };
  population: CouplingPopulation;
}
export interface CouplingFilter { outcome: 'all' | 'agree' | 'disagree'; a_status?: CouplingStatus; b_status?: CouplingStatus }
export interface CouplingProject {
  id: number; name: string | null; repo_url: string | null; source_url: string;
  project_entry_license?: string | null; project_entry_attribution?: string | null;
  a: { status: CouplingStatus; text: string | null }; b: { status: CouplingStatus; text: string | null };
}
export interface CouplingPage { snapshot: CouplingSnapshot; projects: CouplingProject[]; total: number; has_more: boolean; next_after: number }
