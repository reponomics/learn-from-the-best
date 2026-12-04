import { FINDING_EVIDENCE_ENABLED } from './finding-features'
import { onScopeDispose, ref, watch } from 'vue'
import { request } from './api'
import { checkStudySnapshot, pinStudy } from './study-refresh'
import type { CouplingDetail, CouplingFilter, CouplingPage, CouplingPair, CouplingProject, CouplingResult, CouplingSelection } from './coupling-findings-types'

export function couplingParams(selection: CouplingSelection) {
  return new URLSearchParams(Object.entries(selection).map(([key, value]) => [key, String(value)]))
}
export function researchCsv(rows: (string | number | null)[][]) {
  return rows.map(row => row.map(value => {
    const text = String(value ?? ''), safe = typeof value === 'string' && /^\s*[=+@-]/.test(text) ? `'${text}` : text
    return `"${safe.replaceAll('"', '""')}"`
  }).join(',')).join('\r\n') + '\r\n'
}
export function downloadResearch(content: string, filename: string) {
  const url = URL.createObjectURL(new Blob([content], { type: 'text/csv;charset=utf-8' }))
  const link = document.createElement('a'); link.href = url; link.download = filename
  link.click(); URL.revokeObjectURL(url)
}
export function couplingCsv(result: CouplingResult) {
  const selection = result.selection
  return researchCsv([['criterion_a', 'criterion_b', 'comparable', 'met_met', 'met_unmet', 'unmet_met', 'unmet_unmet', 'phi', 'agreement_percent', 'minimum_state_count', 'population', 'track', 'scope', 'cross_references', 'minimum_comparable', 'minimum_state', 'sort', 'query', 'snapshot_sha256', 'generation'],
    ...result.pairs.map(row => [row.a, row.b, row.n, ...row.cells, row.phi, row.agreement_percent, row.minority, selection.population, selection.track, selection.scope, selection.reuse, selection.min_n, selection.min_state, selection.sort, selection.q, result.snapshot.sha256, result.snapshot.generation || ''])])
}

export function useCouplingFindings() {
  const selection = ref<CouplingSelection>({ population: 'all', track: 'all', scope: 'all', reuse: 'all', min_n: 100, min_state: 20, sort: 'phi', q: '' })
  const result = ref<CouplingResult | null>(null), busy = ref(false), error = ref('')
  const selected = ref<CouplingPair | null>(null), detail = ref<CouplingDetail | null>(null), detailBusy = ref(false), detailError = ref('')
  const filter = ref<CouplingFilter>({ outcome: 'all' }), projects = ref<CouplingProject[]>([])
  const evidenceBusy = ref(false), evidenceError = ref(''), total = ref(0), hasMore = ref(false), next = ref(0)
  const exportBusy = ref(false), exportError = ref('')
  let summaryToken = 0, detailToken = 0, evidenceToken = 0, exportToken = 0
  let summaryAbort: AbortController | undefined, detailAbort: AbortController | undefined, evidenceAbort: AbortController | undefined, exportAbort: AbortController | undefined

  function resetEvidence() { projects.value = []; total.value = 0; hasMore.value = false; next.value = 0 }
  function closePair() {
    detailToken++; detailAbort?.abort(); evidenceToken++; evidenceAbort?.abort()
    selected.value = null; detail.value = null; detailBusy.value = false; detailError.value = ''
    resetEvidence(); evidenceBusy.value = false; evidenceError.value = ''
  }
  async function loadSummary() {
    const token = ++summaryToken
    summaryAbort?.abort(); summaryAbort = new AbortController(); closePair()
    exportToken++; exportAbort?.abort(); exportBusy.value = false; exportError.value = ''
    busy.value = true; error.value = ''; result.value = null
    try {
      const response = await request<CouplingResult>(`/api/coupling-findings?${couplingParams(selection.value)}`, summaryAbort.signal)
      if (token === summaryToken) result.value = response
    } catch (cause) { if (token === summaryToken) error.value = (cause as Error).message }
    finally { if (token === summaryToken) busy.value = false }
  }
  function pairParams() {
    const params = couplingParams(selection.value)
    params.set('pair', selected.value!.id); pinStudy(params, result.value?.snapshot)
    return params
  }
  async function loadDetail() {
    if (!selected.value) return
    const token = ++detailToken
    detailAbort?.abort(); detailAbort = new AbortController(); detailBusy.value = true; detailError.value = ''; detail.value = null
    try {
      const response = await request<CouplingDetail>(`/api/coupling-pair?${pairParams()}`, detailAbort.signal)
      if (token !== detailToken) return
      if (result.value) checkStudySnapshot(result.value.snapshot, response.snapshot)
      detail.value = response
    } catch (cause) { if (token === detailToken) detailError.value = (cause as Error).message }
    finally { if (token === detailToken) detailBusy.value = false }
  }
  function evidenceParams(after: number) {
    const params = pairParams(); params.set('after', String(after)); params.set('outcome', filter.value.outcome)
    if (filter.value.a_status) params.set('a_status', filter.value.a_status)
    if (filter.value.b_status) params.set('b_status', filter.value.b_status)
    return params
  }
  function acceptEvidence(response: CouplingPage, after: number) {
    if (result.value) checkStudySnapshot(result.value.snapshot, response.snapshot)
    projects.value = after ? [...projects.value, ...response.projects] : response.projects
    total.value = response.total; hasMore.value = response.has_more; next.value = response.next_after
  }
  async function loadEvidence(after = 0) {
    if (!FINDING_EVIDENCE_ENABLED || !selected.value) return
    const token = ++evidenceToken
    evidenceAbort?.abort(); evidenceAbort = new AbortController(); evidenceBusy.value = true; evidenceError.value = ''
    if (!after) resetEvidence()
    try {
      const response = await request<CouplingPage>(`/api/coupling-finding-projects?${evidenceParams(after)}`, evidenceAbort.signal)
      if (token === evidenceToken) acceptEvidence(response, after)
    } catch (cause) { if (token === evidenceToken) evidenceError.value = (cause as Error).message }
    finally { if (token === evidenceToken) evidenceBusy.value = false }
  }
  async function exportCsv() {
    if (!result.value) return
    const token = ++exportToken, snapshot = result.value.snapshot
    exportAbort?.abort(); exportAbort = new AbortController(); exportBusy.value = true; exportError.value = ''
    const params = couplingParams(selection.value); params.set('limit', 'all'); pinStudy(params, snapshot)
    try {
      const response = await request<CouplingResult>(`/api/coupling-findings?${params}`, exportAbort.signal)
      if (token !== exportToken) return
      checkStudySnapshot(snapshot, response.snapshot)
      downloadResearch(couplingCsv(response), 'criterion-coupling.csv')
    } catch (cause) { if (token === exportToken) exportError.value = (cause as Error).message }
    finally { if (token === exportToken) exportBusy.value = false }
  }
  function openPair(row: CouplingPair) { selected.value = row; filter.value = { outcome: 'all' }; void loadDetail(); void loadEvidence() }
  function filterEvidence(value: CouplingFilter) { filter.value = value; void loadEvidence() }
  function more() { if (hasMore.value && !evidenceBusy.value) void loadEvidence(next.value) }
  function retryEvidence() { void loadEvidence(next.value) }
  watch(selection, () => void loadSummary(), { deep: true, immediate: true })
  onScopeDispose(() => { summaryToken++; summaryAbort?.abort(); exportToken++; exportAbort?.abort(); closePair() })
  return { selection, result, busy, error, selected, detail, detailBusy, detailError, filter, projects, evidenceBusy, evidenceError,
    total, hasMore, exportBusy, exportError, loadSummary, loadDetail, openPair, closePair, filterEvidence, more, retryEvidence, exportCsv }
}
