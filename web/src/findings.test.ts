import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { effectScope, nextTick, type EffectScope } from 'vue'
import { cohortLabel, criterionLabel, findingParams, rankingCsv, reasonLabel, safeHttpUrl, snapshotDate, useFindings } from './findings'
import type { FindingProjectPage, FindingsResult } from './findings-types'
import { studyReplacedMessage } from './study-refresh'

const features = vi.hoisted(() => ({ FINDING_EVIDENCE_ENABLED: true }))
vi.mock('./finding-features', () => features)
beforeEach(() => { features.FINDING_EVIDENCE_ENABLED = true })

const result: FindingsResult = {
  snapshot: { sha256: 'snapshot-hash', acquired_at: '2026-12-01T00:00:00Z', projects: 14662, catalog_revision: 'catalog-revision' },
  cohort: { level: 'silver', mode: 'remaining', value: 1, denominator: 144, candidates: 146, prerequisite_excluded: 2, score_mismatch_excluded: 0, criteria_count: 55 },
  ranking: [{ criterion: 'access_continuity', description: 'Continuity is required.', projects: 104, percent_of_cohort: 72.22, sole_remaining: 104, reasons: { unmet_required: 100, unanswered: 4 } }],
}
const page = (id = 1, hasMore = false): FindingProjectPage => ({
  projects: [{ id, name: `Project ${id}`, repo_url: null, percentage: 98, remaining: 1, reason: 'unmet_required', status: 'Unmet', text: 'One maintainer.', created_at: null, source_url: `https://www.bestpractices.dev/en/projects/${id}` }],
  total: 104, has_more: hasMore, next_after: id,
})
interface PendingRequest { url: string; signal?: AbortSignal; resolve: (value: unknown) => void; reject: (error: Error) => void }
let requests: PendingRequest[], scopes: EffectScope[]
const flush = async () => { for (let i = 0; i < 8; i++) await Promise.resolve(); await nextTick() }
async function respond(index: number, value: unknown) { requests[index]!.resolve({ ok: true, json: async () => value }); await flush() }
function start(snapshot?: FindingsResult['snapshot']) { const scope = effectScope(); scopes.push(scope); return scope.run(() => useFindings(snapshot))! }
beforeEach(() => {
  requests = []; scopes = []
  vi.stubGlobal('fetch', vi.fn((url: string, options: { signal?: AbortSignal }) => new Promise((resolve, reject) => {
    requests.push({ url, signal: options.signal, resolve, reject })
  })))
})
afterEach(() => { scopes.forEach(scope => scope.stop()); vi.unstubAllGlobals() })

describe('finding labels and exports', () => {
  it('formats readable labels without implying every Unmet answer fails', () => {
    expect(reasonLabel('unmet_missing_justification')).toBe('Unmet SHOULD, explanation required')
    expect(reasonLabel('future_reason')).toBe('future reason')
    expect(criterionLabel('access_continuity')).toBe('Access continuity')
    expect(criterionLabel('test_statement_coverage80')).toBe('Statement coverage of 80%')
    expect(criterionLabel('test_statement_coverage90')).toBe('Statement coverage of 90%')
    expect(criterionLabel('regression_tests_added50')).toBe('Regression tests for 50% of bug fixes')
    expect(criterionLabel('')).toBe('')
    expect(cohortLabel({ level: 'silver', mode: 'remaining', value: 1 })).toBe('exactly one condition remaining')
    expect(cohortLabel({ level: 'silver', mode: 'remaining', value: 5 })).toBe('one to 5 conditions remaining')
    expect(cohortLabel({ level: 'gold', mode: 'percentage', value: 98 })).toBe('98–99% complete')
    expect(snapshotDate('2026-12-02T00:30:00+02:00')).toBe('1 December 2026')
    expect(snapshotDate('unknown')).toBe('Date unavailable')
  })
  it('only permits ordinary http(s) links and creates explicit selection parameters', () => {
    expect(safeHttpUrl('https://example.org/repo')).toBe('https://example.org/repo')
    expect(safeHttpUrl('http://example.org')).toBe('http://example.org/')
    for (const value of [null, '', 'broken', 'javascript:alert(1)', 'data:text/html,test']) expect(safeHttpUrl(value)).toBeNull()
    expect(Object.fromEntries(findingParams(result.cohort))).toEqual({ level: 'silver', mode: 'remaining', value: '1' })
  })
  it('exports all rows including zero counts with denominator and snapshot identity', () => {
    const csv = rankingCsv({ ...result, ranking: [...result.ranking, { ...result.ranking[0]!, criterion: 'a"b', projects: 0, percent_of_cohort: null }] })
    expect(csv).toContain('"cohort_projects"')
    expect(csv).toContain('"104","72.22","104","144","silver","remaining","1","snapshot-hash"')
    expect(csv).toContain('"a""b","0",""')
  })
})

describe('findings request lifecycle', () => {
  it('pins the initial explorer cohort and later selections to the narrative publication', async () => {
    const snapshot = { ...result.snapshot, generation: 'narrative-generation' }
    const state = start(snapshot)
    expect(requests[0]!.url).toBe('/api/findings?level=silver&mode=remaining&value=1&generation=narrative-generation')
    await respond(0, { ...result, snapshot })
    expect(state.result.value?.snapshot.generation).toBe('narrative-generation')
    state.selectCohort({ level: 'gold', mode: 'remaining', value: 3 }); await nextTick()
    expect(requests[1]!.url).toBe('/api/findings?level=gold&mode=remaining&value=3&generation=narrative-generation')
    await respond(1, { ...result, snapshot, cohort: { ...result.cohort, level: 'gold', value: 3 } })
    expect(state.result.value?.cohort.level).toBe('gold')
    expect(state.error.value).toBe('')
  })

  it.each(['sha256', 'generation'] as const)('rejects an explorer response with a different %s from its narrative', async key => {
    const snapshot = { ...result.snapshot, generation: 'narrative-generation' }
    const state = start(snapshot)
    await respond(0, { ...result, snapshot: { ...snapshot, [key]: 'replacement' } })
    expect(state.result.value).toBeNull()
    expect(state.rows.value).toEqual([])
    expect(state.error.value).toBe(studyReplacedMessage)
    expect(state.busy.value).toBe(false)
  })

  it('defaults to hidden evidence and ignores all evidence actions when disabled', async () => {
    const defaults = await vi.importActual<typeof import('./finding-features')>('./finding-features')
    expect(defaults.FINDING_EVIDENCE_ENABLED).toBe(false)
    features.FINDING_EVIDENCE_ENABLED = false
    const state = start(); await respond(0, result)
    state.openEvidence(result.ranking[0]!)
    state.filterEvidence({ reason: 'unanswered', sole: false })
    state.more(); state.retryEvidence(); await flush()
    expect(state.selected.value).toBeNull()
    expect(requests).toHaveLength(1)
  })

  it('loads a default cohort then filters and paginates its exact evidence', async () => {
    const state = start()
    expect(state.busy.value).toBe(true)
    expect(state.rows.value).toEqual([])
    expect(requests[0]!.url).toBe('/api/findings?level=silver&mode=remaining&value=1')
    state.more(); state.retryEvidence(); expect(requests).toHaveLength(1)
    await respond(0, result)
    expect(state.rows.value).toEqual(result.ranking)
    state.openEvidence(result.ranking[0]!, true)
    expect(requests[1]!.url).toContain('sole=1')
    expect(state.sole.value).toBe(true)
    await respond(1, page(40, true))
    expect(state.evidenceTotal.value).toBe(104)
    state.more(); state.more()
    expect(requests).toHaveLength(3)
    expect(requests[2]!.url).toContain('after=40')
    await respond(2, page(71))
    expect(state.projects.value.map(project => project.id)).toEqual([40, 71])
    state.more(); expect(requests).toHaveLength(3)
    state.filterEvidence({ reason: 'unanswered', sole: false })
    expect(state.projects.value).toEqual([])
    expect(requests[3]!.url).toContain('reason=unanswered')
    expect(requests[3]!.url).not.toContain('sole=')
    await respond(3, page())
    state.closeEvidence()
    expect(state.selected.value).toBeNull()
    expect(state.projects.value).toEqual([])
  })

  it('discards outdated summaries and errors when cohorts change', async () => {
    const state = start()
    state.selectCohort({ level: 'gold', mode: 'percentage', value: 98 }); await nextTick()
    expect(requests[0]!.signal?.aborted).toBe(true)
    await respond(0, result)
    expect(state.result.value).toBeNull()
    state.selectCohort({ level: 'passing', mode: 'remaining', value: 3 }); await nextTick()
    requests[1]!.reject(new Error('Old error')); await flush()
    expect(state.error.value).toBe('')
    expect(state.busy.value).toBe(true)
    const nextResult = { ...result, ranking: [{ ...result.ranking[0]!, projects: 0 }] }
    await respond(2, nextResult)
    expect(state.rows.value).toEqual([])
    expect(state.busy.value).toBe(false)
  })

  it('retries failed summaries and cancels pending evidence on a cohort change', async () => {
    const state = start()
    requests[0]!.reject(new Error('Analysis unavailable')); await flush()
    expect(state.error.value).toBe('Analysis unavailable')
    expect(state.busy.value).toBe(false)
    void state.loadSummary(); await respond(1, result)
    expect(state.error.value).toBe('')
    state.openEvidence(result.ranking[0]!)
    state.selectCohort({ level: 'gold', mode: 'remaining', value: 1 }); await nextTick()
    expect(requests[2]!.signal?.aborted).toBe(true)
    await respond(2, page())
    expect(state.projects.value).toEqual([])
    expect(state.selected.value).toBeNull()
    await respond(3, result)
  })

  it('keeps loaded evidence when another page fails and retries its cursor', async () => {
    const state = start(); await respond(0, result)
    state.openEvidence(result.ranking[0]!); await respond(1, page(10, true))
    state.more(); requests[2]!.reject(new Error('Page unavailable')); await flush()
    expect(state.projects.value).toHaveLength(1)
    expect(state.evidenceError.value).toBe('Page unavailable')
    state.retryEvidence()
    expect(requests[3]!.url).toContain('after=10')
    await respond(3, page(20))
    expect(state.projects.value.map(project => project.id)).toEqual([10, 20])
    expect(state.evidenceError.value).toBe('')
  })

  it('ignores stale evidence successes and failures across filters and close', async () => {
    const state = start(); await respond(0, result)
    state.openEvidence(result.ranking[0]!)
    state.filterEvidence({ reason: 'unanswered', sole: true })
    expect(requests[1]!.signal?.aborted).toBe(true)
    requests[1]!.reject(new Error('Stale failure')); await flush()
    expect(state.evidenceError.value).toBe('')
    expect(state.evidenceBusy.value).toBe(true)
    state.closeEvidence(); await respond(2, page())
    expect(state.projects.value).toEqual([])
    expect(state.evidenceBusy.value).toBe(false)
  })

  it('aborts outstanding summary and evidence requests on disposal', async () => {
    const state = start(); await respond(0, result)
    state.openEvidence(result.ranking[0]!)
    scopes[0]!.stop()
    expect(requests[0]!.signal?.aborted).toBe(true)
    expect(requests[1]!.signal?.aborted).toBe(true)
    requests[1]!.reject(new Error('Disposed')); await flush()
    expect(state.evidenceError.value).toBe('')
    expect(state.projects.value).toEqual([])
  })
})
