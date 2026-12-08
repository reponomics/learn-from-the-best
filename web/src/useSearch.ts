import { computed, ref, watch, onScopeDispose, type Ref } from 'vue'
import { ApiError, request } from './api'
import { projectResults, searchParams, validate } from './search'
import type { Answer, Project, Page, Selection } from './types'

export function useSearch(selection: Ref<Selection>, enabled: Ref<boolean> = ref(true)) {
  const rows = ref<Answer[]>([]), projects = ref<Project[]>([])
  const busy = ref(false), total = ref<number | null>(null), error = ref(''), countError = ref(false)
  const projectsTotal = ref<number | null>(null)
  const hasMore = ref(false), next = ref(0), queryMs = ref(0)
  const displayed = ref<Selection | null>(null), pending = ref(false)
  const failed = ref<{ snapshot: Selection; after: number } | null>(null)
  const canRetry = computed(() => failed.value !== null && !busy.value)
  let generation = 0, controller: AbortController | undefined, timer: ReturnType<typeof setTimeout>
  let countTimer: ReturnType<typeof setTimeout> | undefined
  function cancel() { generation++; controller?.abort(); clearTimeout(timer); clearTimeout(countTimer); failed.value = null }
  async function count(snapshot: Selection, token: number, signal: AbortSignal, attempt = 0) {
    const endpoint = projectResults(snapshot.filters) ? 'project-count' : 'count'
    try {
      const result = await request<{ total: number; projects_total?: number }>(`/api/${endpoint}?${searchParams(snapshot)}`, signal)
      if (token === generation) {
        total.value = result.total
        projectsTotal.value = result.projects_total ?? null
      }
    } catch (error) {
      if (token !== generation || signal.aborted) return
      if (error instanceof ApiError && error.code === 'count_busy' && attempt < 10) {
        countTimer = setTimeout(() => void count(snapshot, token, signal, attempt + 1), 1000)
      } else countError.value = true
    }
  }
  function applyPage(result: Page, snapshot: Selection, after: number) {
    rows.value = after ? [...rows.value, ...(result.rows || [])] : result.rows || []
    projects.value = after ? [...projects.value, ...(result.projects || [])] : result.projects || []
    displayed.value = snapshot; next.value = result.next_after; hasMore.value = result.has_more
    queryMs.value = result.query_ms; pending.value = false
  }
  async function load(snapshot: Selection, after: number, token: number) {
    controller = new AbortController()
    const signal = controller.signal
    busy.value = true; error.value = ''; failed.value = null
    const isProjects = projectResults(snapshot.filters)
    try {
      const result = await request<Page>(`/api/${isProjects ? 'project-search' : 'search'}?${searchParams(snapshot, after)}`, signal)
      if (token !== generation) return
      applyPage(result, snapshot, after)
      if (!after) { total.value = null; projectsTotal.value = null; countError.value = false; void count(snapshot, token, signal) }
    } catch (e) {
      if (token === generation) { error.value = (e as Error).message; failed.value = { snapshot, after } }
    } finally { if (token === generation) busy.value = false }
  }
  function clearResults() {
    rows.value = []; projects.value = []; displayed.value = null
    total.value = null; projectsTotal.value = null; countError.value = false
    hasMore.value = false; pending.value = false; error.value = ''
  }
  watch([selection, enabled], ([value, allowed]) => {
    cancel(); busy.value = false; pending.value = true
    if (!allowed) { clearResults(); return }
    const snapshot = JSON.parse(JSON.stringify(value)) as Selection
    const problem = validate(snapshot)
    error.value = problem
    if (problem) return
    const token = generation
    timer = setTimeout(() => void load(snapshot, 0, token), 150)
  }, { deep: true, immediate: true })
  function more() {
    if (busy.value || pending.value || !hasMore.value || !displayed.value) return
    void load(displayed.value, next.value, generation)
  }
  function retry() {
    if (!canRetry.value || !failed.value) return
    void load(failed.value.snapshot, failed.value.after, generation)
  }
  function retryCount() {
    if (!displayed.value || pending.value) return
    countError.value = false
    clearTimeout(countTimer)
    void count(displayed.value, generation, controller?.signal || new AbortController().signal)
  }
  onScopeDispose(cancel)
  return { rows, projects, busy, total, projectsTotal, error, countError, hasMore, displayed, pending, queryMs, more, canRetry, retry, retryCount }
}
