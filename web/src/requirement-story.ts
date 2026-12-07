import { onScopeDispose, ref } from 'vue'
import { request } from './api'
import { findingParams } from './findings'
import type { FindingRow, FindingSelection, FindingsResult } from './findings-types'
import { checkStudySnapshot, pinStudy } from './study-refresh'

export interface RequirementStory {
  silver: FindingsResult;
  wider: FindingsResult[];
  levels: FindingsResult[];
}

export function focusRow(result: FindingsResult): FindingRow | undefined {
  return result.ranking.find(row => row.criterion === 'access_continuity')
}

export function share(count: number, total: number): number | null {
  return total > 0 ? count / total * 100 : null
}

/** Include ties at the cutoff so a short comparison never invents a winner. */
export function topRows(result: FindingsResult, limit = 3): FindingRow[] {
  if (limit < 1) return []
  const rows = result.ranking.filter(row => row.projects > 0)
    .sort((a, b) => b.projects - a.projects || a.criterion.localeCompare(b.criterion))
  const cutoff = rows[limit - 1]?.projects ?? 0
  return rows.filter(row => row.projects >= cutoff)
}

async function readCohort(selection: FindingSelection, signal: AbortSignal, anchor?: FindingsResult) {
  const params = findingParams(selection)
  pinStudy(params, anchor?.snapshot)
  const result = await request<FindingsResult>(`/api/findings?${params}`, signal)
  if (anchor) checkStudySnapshot(anchor.snapshot, result.snapshot)
  return result
}

export function useRequirementStory() {
  const story = ref<RequirementStory | null>(null)
  const busy = ref(false), error = ref('')
  let generation = 0
  let controller: AbortController | undefined

  async function load() {
    const token = ++generation
    controller?.abort()
    controller = new AbortController()
    const activeController = controller
    story.value = null; busy.value = true; error.value = ''
    try {
      const silver = await readCohort({ level: 'silver', mode: 'remaining', value: 1 }, activeController.signal)
      if (token !== generation) return
      const [three, five, passing, gold] = await Promise.all([
        readCohort({ level: 'silver', mode: 'remaining', value: 3 }, activeController.signal, silver),
        readCohort({ level: 'silver', mode: 'remaining', value: 5 }, activeController.signal, silver),
        readCohort({ level: 'passing', mode: 'remaining', value: 1 }, activeController.signal, silver),
        readCohort({ level: 'gold', mode: 'remaining', value: 1 }, activeController.signal, silver),
      ])
      if (token === generation) story.value = { silver, wider: [silver, three, five], levels: [passing, silver, gold] }
    } catch (cause) {
      activeController.abort()
      if (token === generation) error.value = cause instanceof Error ? cause.message : 'The study could not be loaded. Please retry.'
    } finally {
      if (token === generation) busy.value = false
    }
  }

  onScopeDispose(() => { generation++; controller?.abort(); busy.value = false })
  void load()
  return { story, busy, error, load }
}
