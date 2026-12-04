import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { defineComponent, h, ref } from 'vue'
import { flushPromises, mount } from '@vue/test-utils'
import { useFindings } from './findings'
import { useLanguageFindings } from './language-findings'
import { checkStudySnapshot, pinStudy } from './study-refresh'

const features = vi.hoisted(() => ({ FINDING_EVIDENCE_ENABLED: true }))
vi.mock('./finding-features', () => features)
beforeEach(() => { features.FINDING_EVIDENCE_ENABLED = true })

afterEach(() => { vi.unstubAllGlobals() })

describe('published study refresh', () => {
  it('pins requests and rejects a different export or generation', () => {
    const params = new URLSearchParams()
    pinStudy(params, undefined)
    pinStudy(params, { sha256: 'data' })
    expect(params.toString()).toBe('')
    pinStudy(params, { sha256: 'data', generation: 'one' })
    expect(params.get('generation')).toBe('one')
    expect(() => checkStudySnapshot({ sha256: 'data', generation: 'one' }, { sha256: 'data', generation: 'one' })).not.toThrow()
    expect(() => checkStudySnapshot({ sha256: 'data' }, undefined)).not.toThrow()
    expect(() => checkStudySnapshot({ sha256: 'data' }, { sha256: 'other' })).toThrow('Reload the page')
    expect(() => checkStudySnapshot({ sha256: 'data', generation: 'one' }, { sha256: 'data', generation: 'two' })).toThrow('Reload the page')
  })

  it('loads a new publication without losing cohort settings and clears old evidence', async () => {
    const revision = ref(0)
    const snapshot = () => ({ sha256: `snapshot-${revision.value}`, generation: `generation-${revision.value}`, projects: 10, acquired_at: '2026-12-01T00:00:00Z' })
    const fetch = vi.fn(async (address: string) => {
      const url = new URL(address, 'https://example.test')
      let data: unknown = { snapshot: snapshot(), projects: [], total: 0, has_more: false, next_after: 0 }
      if (url.pathname === '/api/findings') data = { snapshot: snapshot(), ranking: [], cohort: { level: url.searchParams.get('level') } }
      if (url.pathname === '/api/language-findings') data = { snapshot: snapshot(), languages: [], grouping: url.searchParams.get('grouping') }
      return { ok: true, json: async () => data }
    })
    vi.stubGlobal('fetch', fetch)
    let hurdles!: ReturnType<typeof useFindings>, languages!: ReturnType<typeof useLanguageFindings>
    const wrapper = mount(defineComponent({ setup() { hurdles = useFindings(); languages = useLanguageFindings(); return () => h('div') } }))
    await flushPromises()
    hurdles.selectCohort({ level: 'gold', mode: 'remaining', value: 3 })
    languages.grouping.value = 'cumulative'
    await flushPromises()
    hurdles.openEvidence({ criterion: 'test', description: '', projects: 1, percent_of_cohort: 100, sole_remaining: 1, reasons: {} })
    languages.openEvidence({ id: 'python', label: 'Python', level: 'gold' })
    await flushPromises()
    const previousGeneration = snapshot().generation
    const evidenceRequests = fetch.mock.calls.map(([url]) => url).filter(url => url.includes('projects?'))
    expect(evidenceRequests).toHaveLength(2)
    expect(evidenceRequests.every(url => new URL(url, 'https://example.test').searchParams.get('generation') === previousGeneration)).toBe(true)
    revision.value++
    void hurdles.loadSummary()
    void languages.loadSummary()
    await flushPromises()
    expect(hurdles.selection.value).toEqual({ level: 'gold', mode: 'remaining', value: 3 })
    expect(languages.grouping.value).toBe('cumulative')
    expect(hurdles.result.value?.snapshot.generation).toBe(snapshot().generation)
    expect(languages.result.value?.snapshot.generation).toBe(snapshot().generation)
    expect(hurdles.selected.value).toBeNull()
    expect(languages.selected.value).toBeNull()
    wrapper.unmount()
  })

  it('does not append evidence from a mismatched publication', async () => {
    vi.stubGlobal('fetch', vi.fn(async (address: string) => {
      let data: unknown = { snapshot: { sha256: 'new', generation: 'new' }, projects: [{ id: 1 }], total: 1, has_more: false, next_after: 1 }
      if (address.startsWith('/api/findings?')) data = { snapshot: { sha256: 'old', generation: 'old' }, ranking: [] }
      if (address.startsWith('/api/language-findings?')) data = { snapshot: { sha256: 'old', generation: 'old' }, languages: [] }
      return { ok: true, json: async () => data }
    }))
    let hurdles!: ReturnType<typeof useFindings>, languages!: ReturnType<typeof useLanguageFindings>
    const wrapper = mount(defineComponent({ setup() { hurdles = useFindings(); languages = useLanguageFindings(); return () => h('div') } }))
    await flushPromises()
    hurdles.openEvidence({ criterion: 'test', description: '', projects: 1, percent_of_cohort: 100, sole_remaining: 1, reasons: {} })
    languages.openEvidence({ id: 'python', label: 'Python', level: 'gold' })
    await flushPromises()
    expect(hurdles.projects.value).toEqual([])
    expect(languages.projects.value).toEqual([])
    expect(hurdles.evidenceError.value).toContain('Reload the page')
    expect(languages.evidenceError.value).toContain('Reload the page')
    wrapper.unmount()
  })
})
