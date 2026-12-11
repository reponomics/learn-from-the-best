import type { ResponseGroup } from './response-selection'
export type RecordedStatus = 'Met' | 'Unmet' | 'N/A' | '?' | 'No status'
export type Track = 'all' | 'metal' | 'baseline'
export type MetalLevel = 'passing' | 'silver' | 'gold'
export type BaselineLevel = 'baseline-1' | 'baseline-2' | 'baseline-3'
export type SeriesSelection<T extends string = MetalLevel | BaselineLevel> = 'all' | 'none' | T[]
export type Range = [number, number]
export interface Criterion { id: string; description?: string; track?: string; level?: string }
export interface Language { id: string; label: string; count?: number }
export interface Project { id: number; name: string | null; repo_url?: string | null; project_entry_attribution?: string | null; evidence?: Answer[] }
export interface Answer {
  id?: number | null; project_id: number; project_name: string | null; repo_url?: string | null;
  project_entry_attribution?: string | null;
  criterion: string; text: string; status: string | number | null; status_label?: string;
  track: string; track_label?: string; level?: string; level_label?: string; also_levels?: string[]; category?: string;
}
export interface Condition { criterion: string; status?: string; text?: string }
export type TriState = 'any' | 'yes' | 'no'
export interface AdvancedFilters {
  na_allowed?: TriState; na_justification_required?: TriState;
  met_justification_required?: TriState; met_url_required?: TriState;
  received_points?: TriState;
  justification_present?: TriState; justification_length?: TriState; justification_url?: TriState;
}
export interface Filters {
  advanced?: AdvancedFilters;
  projects: Project[]; criteria: Criterion[]; categories: string[]; languages: Language[]; statuses: RecordedStatus[]; responseGroup: ResponseGroup | null;
  metalLevel: SeriesSelection<MetalLevel>; baselineLevel: SeriesSelection<BaselineLevel>; metal: Range | null; baseline: Range | null;
  baselineAnswered: '' | '0' | '1'; dateField: 'updated_at' | 'created_at'; dateFrom: string; dateTo: string;
  includeEmpty: boolean; conditions: Condition[]; projectsOnly: boolean;
}
export interface Selection { query: string; filters: Filters }
export interface Page { rows?: Answer[]; projects?: Project[]; has_more: boolean; next_after: number; query_ms: number }
export type SearchTarget = 'responses' | 'projects' | 'criteria' | 'languages'
export interface Suggestion { id: string | number; label: string; description?: string; project?: Project; criterion?: Criterion; language?: Language }
