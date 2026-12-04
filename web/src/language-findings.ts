import { onScopeDispose, ref, watch } from 'vue'
import { request } from './api'
import { checkStudySnapshot, pinStudy } from './study-refresh'
import type { FindingLevel } from './findings-types'
import type { SortDirection } from './useTableSort'
import type { LanguageFindingsResult, LanguageGrouping, LanguageProject, LanguageProjectPage, LanguageRow, LanguageSelection } from './language-findings-types'

export const languageLevels: { value: FindingLevel; label: string }[] = [
  { value: 'passing', label: 'Passing' }, { value: 'silver', label: 'Silver' }, { value: 'gold', label: 'Gold' },
]

export function languageRows(rows: LanguageRow[], goldOnly: boolean, query: string, sort: FindingLevel, direction: SortDirection = 'descending'): LanguageRow[] {
  const term = query.trim().toLocaleLowerCase()
  const order = direction === 'ascending' ? 1 : -1
  return rows.filter(row => (!goldOnly || row.levels.gold.projects > 0) && row.label.toLocaleLowerCase().includes(term))
    .sort((a, b) => order * (a.levels[sort].projects - b.levels[sort].projects) || a.label.localeCompare(b.label))
}

function csvCell(value: string | number): string {
  // Recorded labels can be arbitrary text. Prevent spreadsheet formula execution.
  const text = String(value)
  const safe = /^[\s]*[=+@-]/.test(text) ? `'${text}` : text
  return `"${safe.replaceAll('"', '""')}"`
}

export function languageCsv(result: LanguageFindingsResult, rows: LanguageRow[]): string {
  const records: (string | number)[][] = [['language_id', 'language_label', 'badge_level', 'grouping', 'rank', 'projects', 'cohort_share_percent', 'cohort_projects', 'unknown_language', 'no_language', 'snapshot_sha256', 'generation']]
  for (const row of rows) {
    for (const { value } of languageLevels) {
      const count = row.levels[value], cohort = result.cohorts[value]
      records.push([row.id, row.label, value, result.grouping, count.rank ?? '', count.projects, count.percent ?? '',
        cohort.projects, cohort.unknown, cohort.none, result.snapshot.sha256, result.snapshot.generation ?? ''])
    }
  }
  return records.map(row => row.map(csvCell).join(',')).join('\r\n') + '\r\n'
}

export function useLanguageFindings() {
  const grouping = ref<LanguageGrouping>('highest')
  const result = ref<LanguageFindingsResult | null>(null), busy = ref(false), error = ref('')
  const selected = ref<LanguageSelection | null>(null)
  const projects = ref<LanguageProject[]>([]), evidenceBusy = ref(false), evidenceError = ref('')
  const evidenceTotal = ref(0), hasMore = ref(false), next = ref(0)
  let summaryGeneration = 0, evidenceGeneration = 0
  let summaryController: AbortController | undefined, evidenceController: AbortController | undefined

  function closeEvidence() {
    evidenceGeneration++; evidenceController?.abort()
    selected.value = null; projects.value = []; evidenceBusy.value = false
    evidenceError.value = ''; evidenceTotal.value = 0; hasMore.value = false; next.value = 0
  }
  async function loadSummary() {
    const token = ++summaryGeneration
    summaryController?.abort(); summaryController = new AbortController()
    closeEvidence(); busy.value = true; error.value = ''; result.value = null
    try {
      const response = await request<LanguageFindingsResult>(`/api/language-findings?grouping=${grouping.value}`, summaryController.signal)
      if (token === summaryGeneration) result.value = response
    } catch (cause) {
      if (token === summaryGeneration) error.value = (cause as Error).message
    } finally { if (token === summaryGeneration) busy.value = false }
  }
  function evidenceParams(language: LanguageSelection, after: number) {
    const params = new URLSearchParams({ grouping: grouping.value, level: language.level, language: language.id, after: String(after) })
    pinStudy(params, result.value?.snapshot)
    return params
  }
  function acceptEvidencePage(response: LanguageProjectPage, after: number) {
    if (result.value) checkStudySnapshot(result.value.snapshot, response.snapshot)
    projects.value = after ? [...projects.value, ...response.projects] : response.projects
    evidenceTotal.value = response.total; hasMore.value = response.has_more; next.value = response.next_after
  }
  async function loadEvidence(after = 0) {
    if (!selected.value) return
    const token = ++evidenceGeneration
    evidenceController?.abort(); evidenceController = new AbortController()
    const params = evidenceParams(selected.value, after)
    if (!after) { projects.value = []; evidenceTotal.value = 0; hasMore.value = false; next.value = 0 }
    evidenceBusy.value = true; evidenceError.value = ''
    try {
      const response = await request<LanguageProjectPage>(`/api/language-finding-projects?${params}`, evidenceController.signal)
      if (token !== evidenceGeneration) return
      acceptEvidencePage(response, after)
    } catch (cause) {
      if (token === evidenceGeneration) evidenceError.value = (cause as Error).message
    } finally { if (token === evidenceGeneration) evidenceBusy.value = false }
  }
  function openEvidence(value: LanguageSelection) { selected.value = value; void loadEvidence() }
  function more() { if (hasMore.value && !evidenceBusy.value) void loadEvidence(next.value) }
  function retryEvidence() { void loadEvidence(next.value) }
  watch(grouping, () => void loadSummary(), { immediate: true })
  onScopeDispose(() => { summaryGeneration++; summaryController?.abort(); closeEvidence() })
  return { grouping, result, busy, error, selected, projects, evidenceBusy, evidenceError, evidenceTotal, hasMore,
    loadSummary, openEvidence, closeEvidence, more, retryEvidence }
}
