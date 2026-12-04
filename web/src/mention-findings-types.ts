import type { StudySnapshot } from './study-refresh'
export interface MentionSelection { mode: 'url' | 'name' | 'combined'; scope: 'all' | 'external' | 'self' }
export type MentionMetric = 'responses' | 'occurrences' | 'projects'
export interface MentionSnapshot extends StudySnapshot { acquired_at: string; projects: number }
export interface MentionCounts { responses: number; occurrences: number; projects: number; self_responses: number; external_responses: number }
export interface MentionProject {
  id: number; name: string | null; source_url: string; repo_url: string | null; homepage_url: string | null;
  tiered_percentage: number; highest_badge: string; name_policy: { status: string; reason: string; aliases: string[] };
  counts: MentionCounts; rank: number;
}
export interface MentionResult {
  snapshot: MentionSnapshot; selection: MentionSelection;
  population: { projects: number; responses: number; badge_holders: number; matched_responses: number };
  projects: MentionProject[]; notes: string[];
}
export interface MentionDetail {
  snapshot: MentionSnapshot; selection: MentionSelection; project: MentionProject;
  comparisons: (MentionSelection & { counts: MentionCounts })[];
  sources: { id: number; name: string | null; responses: number }[];
}
export interface MentionMatch { kind: 'url' | 'name'; start: number; end: number; value: string }
export interface MentionResponse {
  id: number; criterion_id: string; criterion_label: string; level?: string | null; status: string; text: string; self: boolean; matches: MentionMatch[];
  project: { id: number; name: string | null; source_url: string; repo_url: string | null; project_entry_license: string | null; project_entry_attribution: string | null };
}
export interface MentionPage { snapshot: MentionSnapshot; selection: MentionSelection; project: MentionProject; responses: MentionResponse[]; total: number; has_more: boolean; next_after: number }
