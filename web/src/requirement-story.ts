import { onScopeDispose, ref } from 'vue'
import { request } from './api'
import { findingParams } from './findings'
import type { FindingRow, FindingSelection, FindingsResult, HurdleStudy } from './findings-types'
import { checkStudySnapshot, pinStudy } from './study-refresh'
import { requirementSeries } from './requirement-series'

export interface RequirementStory {
  focused: FindingsResult;
  wider: FindingsResult[];
  levels: FindingsResult[];
}

export function focusRow(result: FindingsResult, criterion = 'access_continuity'): FindingRow | undefined {
  return result.ranking.find(row => row.criterion === criterion)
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

async function readCohort(endpoint: string, selection: FindingSelection, signal: AbortSignal, anchor?: FindingsResult) {
  const params = findingParams(selection)
  pinStudy(params, anchor?.snapshot)
  const result = await request<FindingsResult>(`${endpoint}?${params}`, signal)
  if (anchor) checkStudySnapshot(anchor.snapshot, result.snapshot)
  return result
}

export function useRequirementStory(study: HurdleStudy = 'requirements') {
  const series = requirementSeries[study]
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
      const focused = await readCohort(series.endpoint, { level: series.focusLevel, mode: 'remaining', value: 1 }, activeController.signal)
      if (token !== generation) return
      const otherLevels = series.levels.filter(level => level.value !== series.focusLevel)
      const [three, five, ...others] = await Promise.all([
        ...[3, 5].map(value => readCohort(series.endpoint, { level: series.focusLevel, mode: 'remaining', value }, activeController.signal, focused)),
        ...otherLevels.map(({ value: level }) => readCohort(series.endpoint, { level, mode: 'remaining', value: 1 }, activeController.signal, focused)),
      ])
      if (token === generation) story.value = {
        focused, wider: [focused, three, five],
        levels: series.levels.map(level => [focused, ...others].find(result => result.cohort.level === level.value)!),
      }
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
