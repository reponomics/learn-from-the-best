import { FINDING_EVIDENCE_ENABLED } from './finding-features'
import { onScopeDispose, ref, watch } from 'vue'
import { request } from './api'
import { researchCsv } from './coupling-findings'
import { checkStudySnapshot, pinStudy } from './study-refresh'
import type { MentionDetail, MentionMatch, MentionMetric, MentionPage, MentionProject, MentionResponse, MentionResult, MentionSelection } from './mention-findings-types'

export function mentionParams(selection: MentionSelection) { return new URLSearchParams({ ...selection }) }
export function mentionRows(projects: MentionProject[], query: string, metric: MentionMetric) {
  const term = query.trim().toLocaleLowerCase()
  const rows = projects.filter(project => [project.name, String(project.id), project.repo_url, project.homepage_url].some(value => value?.toLocaleLowerCase().includes(term)))
    .sort((a, b) => b.counts[metric] - a.counts[metric] || a.id - b.id)
  let previous = -1, rank = 0
  return rows.map((row, index) => { if (row.counts[metric] !== previous) rank = index + 1; previous = row.counts[metric]; return { ...row, display_rank: rank } })
}
export function mentionParts(text: string, matches: MentionMatch[]) {
  const spans = matches.map(match => ({ start: Math.max(0, match.start), end: Math.min(text.length, match.end) })).filter(span => span.end > span.start).sort((a, b) => a.start - b.start)
  const merged: { start: number; end: number }[] = []
  for (const span of spans) {
    const last = merged.at(-1)
    if (last && last.end >= span.start) last.end = Math.max(last.end, span.end)
    else merged.push({ ...span })
  }
  const parts: { text: string; mark: boolean }[] = []
  let position = 0
  for (const span of merged) { if (span.start > position) parts.push({ text: text.slice(position, span.start), mark: false }); parts.push({ text: text.slice(span.start, span.end), mark: true }); position = span.end }
  if (position < text.length) parts.push({ text: text.slice(position), mark: false })
  return parts
}
export function mentionCsv(result: MentionResult, rows: MentionProject[], metric: MentionMetric, query: string) {
  return researchCsv([['project_id', 'project_name', 'highest_badge', 'responses', 'occurrences', 'mentioning_project_ids', 'mode', 'scope', 'rank_metric', 'query', 'name_policy', 'repository', 'homepage', 'snapshot_sha256', 'generation'],
    ...rows.map(row => [row.id, row.name || '', row.highest_badge, row.counts.responses, row.counts.occurrences, row.counts.projects, result.selection.mode, result.selection.scope, metric, query, row.name_policy.status, row.repo_url || '', row.homepage_url || '', result.snapshot.sha256, result.snapshot.generation || ''])])
}

export function useMentionFindings() {
  const selection = ref<MentionSelection & { scope: 'external' }>({ mode: 'name', scope: 'external' })
  const result = ref<MentionResult | null>(null), busy = ref(false), error = ref('')
  const selected = ref<MentionProject | null>(null), detail = ref<MentionDetail | null>(null), detailBusy = ref(false), detailError = ref('')
  const responses = ref<MentionResponse[]>([]), evidenceBusy = ref(false), evidenceError = ref(''), total = ref(0), hasMore = ref(false), next = ref(0)
  let summaryToken = 0, detailToken = 0, evidenceToken = 0
  let summaryAbort: AbortController | undefined, detailAbort: AbortController | undefined, evidenceAbort: AbortController | undefined
  function closeProject() {
    detailToken++; detailAbort?.abort(); evidenceToken++; evidenceAbort?.abort()
    selected.value = null; detail.value = null; detailBusy.value = false; detailError.value = ''
    responses.value = []; total.value = 0; hasMore.value = false; next.value = 0; evidenceBusy.value = false; evidenceError.value = ''
  }
  async function loadSummary() {
    const token = ++summaryToken
    summaryAbort?.abort(); summaryAbort = new AbortController(); closeProject()
    busy.value = true; error.value = ''; result.value = null
    try {
      const response = await request<MentionResult>(`/api/mention-findings?${mentionParams(selection.value)}`, summaryAbort.signal)
      if (token === summaryToken) result.value = response
    } catch (cause) { if (token === summaryToken) error.value = (cause as Error).message }
    finally { if (token === summaryToken) busy.value = false }
  }
  function projectParams() { const params = mentionParams(selection.value); params.set('project', String(selected.value!.id)); pinStudy(params, result.value?.snapshot); return params }
  async function loadDetail() {
    if (!selected.value) return
    const token = ++detailToken
    detailAbort?.abort(); detailAbort = new AbortController(); detailBusy.value = true; detailError.value = ''; detail.value = null
    try {
      const response = await request<MentionDetail>(`/api/mention-project?${projectParams()}`, detailAbort.signal)
      if (token !== detailToken) return
      if (result.value) checkStudySnapshot(result.value.snapshot, response.snapshot)
      detail.value = response
    } catch (cause) { if (token === detailToken) detailError.value = (cause as Error).message }
    finally { if (token === detailToken) detailBusy.value = false }
  }
  function acceptEvidence(response: MentionPage, after: number) {
    if (result.value) checkStudySnapshot(result.value.snapshot, response.snapshot)
    responses.value = after ? [...responses.value, ...response.responses] : response.responses
    total.value = response.total; hasMore.value = response.has_more; next.value = response.next_after
  }
  async function loadEvidence(after = 0) {
    if (!FINDING_EVIDENCE_ENABLED || !selected.value) return
    const token = ++evidenceToken
    evidenceAbort?.abort(); evidenceAbort = new AbortController(); evidenceBusy.value = true; evidenceError.value = ''
    if (!after) { responses.value = []; total.value = 0; hasMore.value = false; next.value = 0 }
    const params = projectParams(); params.set('after', String(after))
    try {
      const response = await request<MentionPage>(`/api/mention-finding-responses?${params}`, evidenceAbort.signal)
      if (token === evidenceToken) acceptEvidence(response, after)
    } catch (cause) { if (token === evidenceToken) evidenceError.value = (cause as Error).message }
    finally { if (token === evidenceToken) evidenceBusy.value = false }
  }
  function openProject(project: MentionProject) { selected.value = project; void loadDetail(); void loadEvidence() }
  function more() { if (hasMore.value && !evidenceBusy.value) void loadEvidence(next.value) }
  function retryEvidence() { void loadEvidence(next.value) }
  watch(selection, () => void loadSummary(), { deep: true, immediate: true })
  onScopeDispose(() => { summaryToken++; summaryAbort?.abort(); closeProject() })
  return { selection, result, busy, error, selected, detail, detailBusy, detailError, responses, evidenceBusy, evidenceError, total, hasMore,
    loadSummary, loadDetail, openProject, closeProject, more, retryEvidence }
}
