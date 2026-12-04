import { FINDING_EVIDENCE_ENABLED } from './finding-features'
import { onScopeDispose, ref, watch } from 'vue'
import { request } from './api'
import { checkStudySnapshot, pinStudy } from './study-refresh'
import type { SortDirection } from './useTableSort'
import type { MappingFilter, MappingOutcome, MappingPair, MappingPairResult, MappingProject, MappingProjectPage, MappingResult, MappingSelection } from './mapping-findings-types'

export type MappingSort = 'disagree' | 'agree' | 'comparable'
export const confidenceLabels = ['No inference', 'Weak', 'Moderate', 'Strong']
export function confidenceLabel(value: number | null) { return value === null ? 'No inference' : confidenceLabels[value] }
export function mappingParams(selection: MappingSelection) {
  return new URLSearchParams({ population: selection.population, confidence: String(selection.confidence), reuse: selection.reuse })
}
export function mappingRows(rows: MappingPair[], query: string, sort: MappingSort, direction: SortDirection = 'descending') {
  const term = query.trim().toLocaleLowerCase()
  const order = direction === 'ascending' ? 1 : -1
  return rows.filter(row => [row.source.id, row.source.label, row.target.id, row.target.label, row.source.description, row.target.description].some(value => value.toLocaleLowerCase().includes(term)))
    .sort((a, b) => order * (a.counts[sort] - b.counts[sort]) || a.id.localeCompare(b.id))
}
function csvCell(value: string | number) {
  const text = String(value), safe = /^\s*[=+@-]/.test(text) ? `'${text}` : text
  return `"${safe.replaceAll('"', '""')}"`
}
export function mappingCsv(result: MappingResult, rows: MappingPair[]) {
  const records: (string | number)[][] = [['source_criterion', 'target_criterion', 'population', 'minimum_confidence', 'references', 'pair_population', 'comparable', 'agree', 'disagree', 'disagreement_percent', 'source_unanswered', 'no_qualifying_inference', 'target_unanswered', 'marked_excluded', 'snapshot_sha256', 'mapping_revision', 'generation']]
  for (const row of rows) records.push([row.source.id, row.target.id, result.selection.population, result.selection.confidence, result.selection.reuse,
    row.counts.population, row.counts.comparable, row.counts.agree, row.counts.disagree, row.disagreement_percent ?? '',
    row.counts.no_source, row.counts.skipped, row.counts.missing_target, row.counts.marked_excluded, result.snapshot.sha256, result.snapshot.mapping_revision, result.snapshot.generation ?? ''])
  return records.map(row => row.map(csvCell).join(',')).join('\r\n') + '\r\n'
}

export function useMappingFindings() {
  const selection = ref<MappingSelection>({ population: 'baseline', confidence: 1, reuse: 'all' })
  const result = ref<MappingResult | null>(null), busy = ref(false), error = ref('')
  const selected = ref<MappingPair | null>(null), detail = ref<MappingPairResult | null>(null)
  const detailBusy = ref(false), detailError = ref('')
  const filter = ref<MappingFilter>({ outcome: 'disagree' })
  const projects = ref<MappingProject[]>([]), evidenceBusy = ref(false), evidenceError = ref('')
  const evidenceTotal = ref(0), hasMore = ref(false), next = ref(0)
  let summaryGeneration = 0, detailGeneration = 0, evidenceGeneration = 0
  let summaryController: AbortController | undefined, detailController: AbortController | undefined, evidenceController: AbortController | undefined

  function resetEvidence() { projects.value = []; evidenceTotal.value = 0; hasMore.value = false; next.value = 0 }
  function closePair() {
    detailGeneration++; detailController?.abort(); evidenceGeneration++; evidenceController?.abort()
    selected.value = null; detail.value = null; detailBusy.value = false; detailError.value = ''
    resetEvidence(); evidenceBusy.value = false; evidenceError.value = ''
  }
  async function loadSummary() {
    const token = ++summaryGeneration
    summaryController?.abort(); summaryController = new AbortController()
    closePair(); busy.value = true; error.value = ''; result.value = null
    try {
      const response = await request<MappingResult>(`/api/mapping-findings?${mappingParams(selection.value)}`, summaryController.signal)
      if (token === summaryGeneration) result.value = response
    } catch (cause) {
      if (token === summaryGeneration) error.value = (cause as Error).message
    } finally { if (token === summaryGeneration) busy.value = false }
  }
  function pairParams() {
    const params = mappingParams(selection.value)
    params.set('pair', selected.value!.id)
    pinStudy(params, result.value?.snapshot)
    return params
  }
  async function loadDetail() {
    if (!selected.value) return
    const token = ++detailGeneration
    detailController?.abort(); detailController = new AbortController()
    detail.value = null; detailBusy.value = true; detailError.value = ''
    try {
      const response = await request<MappingPairResult>(`/api/mapping-pair?${pairParams()}`, detailController.signal)
      if (token !== detailGeneration) return
      if (result.value) checkStudySnapshot(result.value.snapshot, response.snapshot)
      detail.value = response
    } catch (cause) {
      if (token === detailGeneration) detailError.value = (cause as Error).message
    } finally { if (token === detailGeneration) detailBusy.value = false }
  }
  function evidenceParams(after: number) {
    const params = pairParams()
    params.set('outcome', filter.value.outcome); params.set('after', String(after))
    if (filter.value.source_status) params.set('source_status', filter.value.source_status)
    if (filter.value.target_status) params.set('target_status', filter.value.target_status)
    return params
  }
  function acceptEvidencePage(response: MappingProjectPage, after: number) {
    if (result.value) checkStudySnapshot(result.value.snapshot, response.snapshot)
    projects.value = after ? [...projects.value, ...response.projects] : response.projects
    evidenceTotal.value = response.total; hasMore.value = response.has_more; next.value = response.next_after
  }
  async function loadEvidence(after = 0) {
    if (!FINDING_EVIDENCE_ENABLED || !selected.value) return
    const token = ++evidenceGeneration
    evidenceController?.abort(); evidenceController = new AbortController()
    if (!after) resetEvidence()
    evidenceBusy.value = true; evidenceError.value = ''
    try {
      const response = await request<MappingProjectPage>(`/api/mapping-finding-projects?${evidenceParams(after)}`, evidenceController.signal)
      if (token !== evidenceGeneration) return
      acceptEvidencePage(response, after)
    } catch (cause) {
      if (token === evidenceGeneration) evidenceError.value = (cause as Error).message
    } finally { if (token === evidenceGeneration) evidenceBusy.value = false }
  }
  function openPair(row: MappingPair, outcome: MappingOutcome) {
    selected.value = row; filter.value = { outcome }
    void loadDetail(); void loadEvidence()
  }
  function filterEvidence(value: MappingFilter) { filter.value = value; void loadEvidence() }
  function more() { if (hasMore.value && !evidenceBusy.value) void loadEvidence(next.value) }
  function retryEvidence() { void loadEvidence(next.value) }
  watch(selection, () => void loadSummary(), { deep: true, immediate: true })
  onScopeDispose(() => { summaryGeneration++; summaryController?.abort(); closePair() })
  return { selection, result, busy, error, selected, detail, detailBusy, detailError, filter, projects,
    evidenceBusy, evidenceError, evidenceTotal, hasMore, loadSummary, loadDetail, openPair, closePair, filterEvidence, more, retryEvidence }
}
