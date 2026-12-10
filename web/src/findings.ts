import { requirementSeries } from './requirement-series'
import { FINDING_EVIDENCE_ENABLED } from './finding-features'
import { computed, onScopeDispose, ref, watch } from 'vue'
import { request } from './api'
import { checkStudySnapshot, pinStudy } from './study-refresh'
import type { FindingProject, FindingProjectPage, FindingRow, FindingSelection, FindingsResult, HurdleStudy } from './findings-types'

export const reasonLabels: Record<string, string> = {
  unmet_required: 'Recorded Unmet', unanswered: 'Unanswered', met_missing_url: 'Met, URL required',
  met_missing_justification: 'Met, explanation required', na_missing_justification: 'N/A, explanation required',
  unmet_missing_justification: 'Unmet SHOULD, explanation required',
}
export function reasonLabel(reason: string): string { return reasonLabels[reason] || reason.replaceAll('_', ' ') }
export function criterionId(criterion: string): string {
  return criterion.replace(/^osps_([a-z]+)_(\d+)_(\d+)$/, (_, category: string, control: string, requirement: string) => `OSPS-${category.toUpperCase()}-${control}.${requirement}`)
}
export function criterionLabel(criterion: string): string {
  const labels: Record<string, string> = {
    osps_ac_03_01: 'Prevent direct commits',
    osps_br_01_03: 'Protect privileged CI/CD access',
    osps_qa_04_01: 'Document project codebases',
    osps_br_06_01: 'Sign releases',
    osps_qa_06_01: 'Run automated tests',
    osps_le_01_01: 'Assert contribution rights',
    osps_qa_07_01: 'Independent human approval',
    osps_sa_03_02: 'Threat modeling',
    osps_vm_04_02: 'Document non-exploitable vulnerabilities',
    test_statement_coverage80: 'Statement coverage of 80%',
    test_statement_coverage90: 'Statement coverage of 90%',
    regression_tests_added50: 'Regression tests for 50% of bug fixes',
  }
  const id = criterionId(criterion)
  if (labels[criterion]) return id !== criterion ? `${id} (${labels[criterion]})` : labels[criterion]
  if (id !== criterion) return id
  const label = criterion.replaceAll('_', ' ').replace(/([a-z])(\d)/g, '$1 $2')
  return label.charAt(0).toUpperCase() + label.slice(1)
}
export function findingParams(selection: FindingSelection): URLSearchParams {
  return new URLSearchParams({ level: selection.level, mode: selection.mode, value: String(selection.value) })
}
export function cohortLabel(selection: FindingSelection): string {
  if (selection.mode === 'percentage') return `${selection.value}–99% complete`
  return selection.value === 1 ? 'exactly one condition remaining' : `one to ${selection.value} conditions remaining`
}
export function snapshotDate(value: string): string {
  const date = new Date(value)
  return Number.isFinite(date.getTime()) ? date.toLocaleDateString('en-GB', { day: 'numeric', month: 'long', year: 'numeric', timeZone: 'UTC' }) : 'Date unavailable'
}
export function safeHttpUrl(value: string | null): string | null {
  try {
    const url = new URL(value || '')
    return ['https:', 'http:'].includes(url.protocol) ? url.href : null
  } catch { return null }
}
export function rankingCsv(result: FindingsResult): string {
  const rows = [
    ['criterion', 'affected_projects', 'cohort_share_percent', 'sole_remaining', 'cohort_projects', 'level', 'mode', 'value', 'snapshot_sha256', 'generation'],
    ...result.ranking.map(row => [row.criterion, row.projects, row.percent_of_cohort ?? '', row.sole_remaining,
      result.cohort.denominator, result.cohort.level, result.cohort.mode, result.cohort.value, result.snapshot.sha256, result.snapshot.generation ?? '']),
  ]
  return rows.map(row => row.map(value => `"${String(value).replaceAll('"', '""')}"`).join(',')).join('\r\n') + '\r\n'
}

export function useFindings(snapshot?: FindingsResult['snapshot'], study: HurdleStudy = 'requirements') {
  const series = requirementSeries[study]
  const selection = ref<FindingSelection>({ level: series.focusLevel, mode: 'remaining', value: 1 })
  const result = ref<FindingsResult | null>(null), busy = ref(false), error = ref('')
  const selected = ref<FindingRow | null>(null), reason = ref(''), sole = ref(false)
  const projects = ref<FindingProject[]>([]), evidenceBusy = ref(false), evidenceError = ref('')
  const evidenceTotal = ref(0), hasMore = ref(false), next = ref(0)
  let summaryGeneration = 0, evidenceGeneration = 0
  let summaryController: AbortController | undefined, evidenceController: AbortController | undefined
  const rows = computed(() => result.value?.ranking.filter(row => row.projects > 0) || [])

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
      const params = findingParams(selection.value)
      pinStudy(params, snapshot)
      const response = await request<FindingsResult>(`${series.endpoint}?${params}`, summaryController.signal)
      if (snapshot) checkStudySnapshot(snapshot, response.snapshot)
      if (token === summaryGeneration) result.value = response
    } catch (cause) {
      if (token === summaryGeneration) error.value = (cause as Error).message
    } finally { if (token === summaryGeneration) busy.value = false }
  }
  function evidenceParams(criterion: string, after: number) {
    const params = findingParams(selection.value)
    pinStudy(params, result.value?.snapshot)
    params.set('criterion', criterion); params.set('after', String(after))
    if (reason.value) params.set('reason', reason.value)
    if (sole.value) params.set('sole', '1')
    return params
  }
  function acceptEvidencePage(response: FindingProjectPage, after: number) {
    if (result.value) checkStudySnapshot(result.value.snapshot, response.snapshot)
    projects.value = after ? [...projects.value, ...response.projects] : response.projects
    evidenceTotal.value = response.total; hasMore.value = response.has_more; next.value = response.next_after
  }
  async function loadEvidence(after = 0) {
    if (!FINDING_EVIDENCE_ENABLED || !selected.value) return
    const token = ++evidenceGeneration
    evidenceController?.abort(); evidenceController = new AbortController()
    const params = evidenceParams(selected.value.criterion, after)
    if (!after) { projects.value = []; evidenceTotal.value = 0; hasMore.value = false; next.value = 0 }
    evidenceBusy.value = true; evidenceError.value = ''
    try {
      const response = await request<FindingProjectPage>(`${series.evidenceEndpoint}?${params}`, evidenceController.signal)
      if (token !== evidenceGeneration) return
      acceptEvidencePage(response, after)
    } catch (cause) {
      if (token === evidenceGeneration) evidenceError.value = (cause as Error).message
    } finally { if (token === evidenceGeneration) evidenceBusy.value = false }
  }
  function selectCohort(value: FindingSelection) { selection.value = value }
  function openEvidence(row: FindingRow, onlySole = false) {
    if (!FINDING_EVIDENCE_ENABLED) return
    selected.value = row; reason.value = ''; sole.value = onlySole
    void loadEvidence()
  }
  function filterEvidence(value: { reason: string; sole: boolean }) {
    reason.value = value.reason; sole.value = value.sole
    void loadEvidence()
  }
  function more() { if (hasMore.value && !evidenceBusy.value) void loadEvidence(next.value) }
  function retryEvidence() { void loadEvidence(next.value) }
  watch(selection, () => void loadSummary(), { immediate: true })
  onScopeDispose(() => { summaryGeneration++; summaryController?.abort(); closeEvidence() })
  return { selection, result, rows, busy, error, selected, reason, sole, projects, evidenceBusy, evidenceError,
    evidenceTotal, hasMore, selectCohort, loadSummary, openEvidence, closeEvidence, filterEvidence, more, retryEvidence }
}
