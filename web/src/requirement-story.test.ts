import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { effectScope, nextTick, type EffectScope } from 'vue'
import type { HurdleLevel, FindingRow, FindingsResult } from './findings-types'
import { focusRow, share, topRows, useRequirementStory } from './requirement-story'
import { studyReplacedMessage } from './study-refresh'

const row = (criterion: string, projects: number): FindingRow => ({
  criterion, projects, description: criterion, percent_of_cohort: null, sole_remaining: projects, reasons: { unmet_required: projects },
})
function cohort(level: HurdleLevel = 'silver', value = 1): FindingsResult {
  return {
    snapshot: { sha256: 'snapshot', generation: 'generation', acquired_at: '2026-12-01T00:00:00Z', projects: 14662, catalog_revision: 'catalog' },
    cohort: { level, mode: 'remaining', value, denominator: 144, candidates: 150, prerequisite_excluded: 6, score_mismatch_excluded: 0, criteria_count: 55 },
    ranking: [row('access_continuity', 104), row('test_statement_coverage80', 10)],
  }
}

interface PendingRequest {
  url: string; signal: AbortSignal;
  resolve: (value: unknown) => void; reject: (error: unknown) => void;
}
let requests: PendingRequest[], scopes: EffectScope[]
const flush = async () => { for (let i = 0; i < 10; i++) await Promise.resolve(); await nextTick() }
async function respond(index: number, value: FindingsResult) {
  requests[index]!.resolve({ ok: true, json: async () => value }); await flush()
}
function start(study?: 'requirements' | 'baseline-requirements') {
  const scope = effectScope(); scopes.push(scope)
  return scope.run(() => useRequirementStory(study))!
}
async function finishSiblings(offset = 1) {
  await respond(offset, cohort('silver', 3))
  await respond(offset + 1, cohort('silver', 5))
  await respond(offset + 2, cohort('passing'))
  await respond(offset + 3, cohort('gold'))
}
beforeEach(() => {
  requests = []; scopes = []
  vi.stubGlobal('fetch', vi.fn((url: string, options: { signal: AbortSignal }) => new Promise((resolve, reject) => {
    requests.push({ url, signal: options.signal, resolve, reject })
  })))
})
afterEach(() => { scopes.forEach(scope => scope.stop()); vi.unstubAllGlobals() })

describe('requirement story comparisons', () => {
  it('keeps every tie at a cutoff without changing the source ranking', () => {
    const source = { ...cohort(), ranking: [row('zero', 0), row('z', 5), row('b', 10), row('a', 10), row('c', 5), row('d', 1)] }
    expect(topRows(source).map(item => item.criterion)).toEqual(['a', 'b', 'c', 'z'])
    expect(topRows(source, 1).map(item => item.criterion)).toEqual(['a', 'b'])
    expect(source.ranking[0]!.criterion).toBe('zero')
    expect(topRows(source, 10)).toHaveLength(5)
    expect(topRows(source, 0)).toEqual([])
    expect(topRows({ ...cohort(), ranking: [] })).toEqual([])
  })

  it('distinguishes an absent focal row and an empty denominator from zero share', () => {
    expect(focusRow(cohort())?.projects).toBe(104)
    expect(focusRow({ ...cohort(), ranking: [] })).toBeUndefined()
    expect(share(104, 144)).toBeCloseTo(72.2222)
    expect(share(0, 144)).toBe(0)
    expect(share(0, 0)).toBeNull()
  })
})

describe('requirement story loading', () => {
  it('anchors the Baseline story on Level 3 and pins its wider and cross-level comparisons', async () => {
    const state = start('baseline-requirements')
    const focused = { ...cohort('baseline-3'), ranking: [row('osps_qa_07_01', 75)] }
    expect(requests.map(item => item.url)).toEqual(['/api/baseline-findings?level=baseline-3&mode=remaining&value=1'])
    await respond(0, focused)
    expect(requests.slice(1).map(item => item.url)).toEqual([
      '/api/baseline-findings?level=baseline-3&mode=remaining&value=3&generation=generation',
      '/api/baseline-findings?level=baseline-3&mode=remaining&value=5&generation=generation',
      '/api/baseline-findings?level=baseline-1&mode=remaining&value=1&generation=generation',
      '/api/baseline-findings?level=baseline-2&mode=remaining&value=1&generation=generation',
    ])
    await respond(4, cohort('baseline-2'))
    await respond(2, cohort('baseline-3', 5))
    await respond(1, cohort('baseline-3', 3))
    expect(state.story.value).toBeNull()
    await respond(3, cohort('baseline-1'))
    expect(state.story.value?.focused).toEqual(focused)
    expect(state.story.value?.levels.map(item => item.cohort.level)).toEqual(['baseline-1', 'baseline-2', 'baseline-3'])
    expect(state.story.value?.wider.map(item => item.cohort.value)).toEqual([1, 3, 5])
    expect(focusRow(focused, 'osps_qa_07_01')?.projects).toBe(75)
    expect(focusRow(focused)).toBeUndefined()
    expect(state.busy.value).toBe(false)
  })

  it('pins every comparison to the initial cohort and publishes only a complete story', async () => {
    const state = start()
    expect(state.busy.value).toBe(true)
    expect(requests.map(item => item.url)).toEqual(['/api/findings?level=silver&mode=remaining&value=1'])
    await respond(0, cohort())
    expect(requests.slice(1).map(item => item.url)).toEqual([
      '/api/findings?level=silver&mode=remaining&value=3&generation=generation',
      '/api/findings?level=silver&mode=remaining&value=5&generation=generation',
      '/api/findings?level=passing&mode=remaining&value=1&generation=generation',
      '/api/findings?level=gold&mode=remaining&value=1&generation=generation',
    ])
    await respond(4, cohort('gold'))
    await respond(2, cohort('silver', 5))
    expect(state.story.value).toBeNull()
    expect(state.busy.value).toBe(true)
    await respond(1, cohort('silver', 3))
    await respond(3, cohort('passing'))
    expect(state.story.value?.wider.map(item => item.cohort.value)).toEqual([1, 3, 5])
    expect(state.story.value?.levels.map(item => item.cohort.level)).toEqual(['passing', 'silver', 'gold'])
    expect(state.story.value?.focused).toEqual(cohort())
    expect(state.busy.value).toBe(false)
  })

  it.each(['sha256', 'generation'] as const)('rejects a comparison from a different %s', async key => {
    const state = start(); await respond(0, cohort())
    const changed = cohort('silver', 3)
    changed.snapshot[key] = 'replacement'
    await respond(1, changed)
    expect(state.error.value).toBe(studyReplacedMessage)
    expect(state.story.value).toBeNull()
    expect(state.busy.value).toBe(false)
    expect(requests.slice(1).every(item => item.signal.aborted)).toBe(true)
  })

  it('retries the complete study after a comparison fails', async () => {
    const state = start(); await respond(0, cohort())
    requests[2]!.reject(new Error('Comparison unavailable')); await flush()
    expect(state.error.value).toBe('Comparison unavailable')
    expect(state.story.value).toBeNull()
    void state.load()
    expect(state.error.value).toBe('')
    expect(requests[5]!.url).not.toContain('generation=')
    await respond(5, cohort())
    await finishSiblings(6)
    expect(state.story.value).not.toBeNull()
    expect(state.busy.value).toBe(false)
  })

  it('discards obsolete anchors before starting their comparisons', async () => {
    const state = start()
    void state.load()
    expect(requests[0]!.signal.aborted).toBe(true)
    await respond(0, cohort())
    expect(requests).toHaveLength(2)
    expect(state.story.value).toBeNull()
    expect(state.busy.value).toBe(true)
    requests[1]!.reject('Unexpected failure'); await flush()
    expect(state.error.value).toBe('The study could not be loaded. Please retry.')
  })

  it('ignores obsolete completed comparisons and their errors during a reload', async () => {
    const state = start(); await respond(0, cohort())
    void state.load()
    await finishSiblings()
    expect(state.story.value).toBeNull()
    expect(state.busy.value).toBe(true)
    await respond(5, cohort())
    void state.load()
    requests[6]!.reject(new Error('Stale error')); await flush()
    expect(state.error.value).toBe('')
    expect(state.busy.value).toBe(true)
    await respond(10, cohort())
    await finishSiblings(11)
    expect(state.story.value).not.toBeNull()
  })

  it('aborts outstanding comparisons on disposal without surfacing their errors', async () => {
    const state = start(); await respond(0, cohort())
    scopes[0]!.stop()
    expect(requests.every(item => item.signal.aborted)).toBe(true)
    requests[1]!.reject(new Error('Disposed')); await flush()
    expect(state.error.value).toBe('')
    expect(state.story.value).toBeNull()
    expect(state.busy.value).toBe(false)
  })
})
