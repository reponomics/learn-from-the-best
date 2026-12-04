import { ref, watch, onScopeDispose, type Ref } from 'vue'
import { request } from './api'
import type { SearchTarget, Suggestion, Project, Criterion, Language } from './types'

export function useSuggestions(term: Ref<string>, target: Ref<SearchTarget>, categories: Ref<string[]> = ref([])) {
  const options = ref<Suggestion[]>([]), error = ref(''), busy = ref(false), completed = ref(false)
  let generation = 0, controller: AbortController | undefined, timer: ReturnType<typeof setTimeout>
  function cancel() { generation++; controller?.abort(); clearTimeout(timer) }
  async function find(query: string, kind: SearchTarget, token: number) {
    controller = new AbortController(); busy.value = true
    const params = new URLSearchParams({ q: query })
    if (kind === 'criteria') for (const category of categories.value) params.append('category', category)
    try {
      const data = await request<{ projects?: Project[]; criteria?: Criterion[]; languages?: Language[] }>(`/api/${kind}?${params}`, controller.signal)
      if (token !== generation) return
      options.value = [
        ...(data.projects || []).map(p => ({ id: p.id, label: p.name || `Project ${p.id}`, description: p.repo_url || '', project: p })),
        ...(data.criteria || []).map(c => ({ id: c.id, label: c.id, description: c.description, criterion: c })),
        ...(data.languages || []).map(l => ({ id: l.id, label: l.label, description: `${l.count?.toLocaleString() || ''} ${l.count === 1 ? 'project' : 'projects'}`, language: l })),
      ]
      completed.value = true
    } catch (e) { if (token === generation) error.value = (e as Error).message }
    finally { if (token === generation) busy.value = false }
  }
  watch([term, target, categories], ([query, kind]) => {
    cancel(); options.value = []; error.value = ''; busy.value = false; completed.value = false
    if (kind === 'responses') return
    if (kind === 'projects' && [...query.trim()].length < 2) return
    if (!query.trim() && kind !== 'languages') return
    const token = generation
    timer = setTimeout(() => void find(query, kind, token), 150)
  }, { immediate: true, deep: true })
  onScopeDispose(cancel)
  return { options, error, busy, completed }
}
