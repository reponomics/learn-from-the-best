import { computed, onScopeDispose, ref } from 'vue'
import { request } from './api'
import type { FindingLevel } from './findings-types'
import type { StudySnapshot } from './study-refresh'

export interface MissingUrlLevel {
  level: FindingLevel; eligible_assessments: number; score_mismatch_excluded: number; verified_assessments: number;
  matching_assessments: number; matching_responses: number;
  justification_qualified_responses: number; justification_qualified_assessments: number;
  assessments_with_only_qualified_url_conditions: number; only_url_responses: number;
  only_url_condition_count_distribution: Record<string, number>;
}
export interface MissingUrlRanking {
  level: FindingLevel; criterion: string; assessments: number; justification_qualified: number; only_url_assessments: number;
}
export interface MissingUrlResult {
  snapshot: StudySnapshot; levels: MissingUrlLevel[]; rankings: MissingUrlRanking[];
  missing_link_rankings?: { level: FindingLevel; criterion: string; assessments: number }[];
}

export function useMissingUrlFindings(initialLevel: FindingLevel | 'all' = 'all') {
  const result = ref<MissingUrlResult | null>(null), busy = ref(false), error = ref('')
  const level = ref<FindingLevel | 'all'>(initialLevel)
  let controller: AbortController | undefined
  async function load() {
    controller?.abort()
    const current = new AbortController(); controller = current
    busy.value = true; error.value = ''; result.value = null
    try {
      const response = await request<MissingUrlResult>('/api/missing-url-findings', current.signal)
      if (!current.signal.aborted) result.value = response
    } catch (cause) {
      if (!current.signal.aborted) error.value = (cause as Error).message
    } finally { if (!current.signal.aborted) busy.value = false }
  }
  const missingLinkRows = computed(() => (result.value?.missing_link_rankings || [])
    .filter(row => (level.value === 'all' || row.level === level.value) && row.assessments > 0)
    .sort((a, b) => b.assessments - a.assessments || a.criterion.localeCompare(b.criterion) || a.level.localeCompare(b.level)))
  void load()
  onScopeDispose(() => controller?.abort())
  return { result, busy, error, level, missingLinkRows, load }
}
