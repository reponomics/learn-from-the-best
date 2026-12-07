import { MAX_CONDITIONS, MAX_QUERY_LENGTH, MIN_QUERY_LENGTH } from './search-limits'
import { describe, expect, it } from 'vitest'
import { categoryLabel, chips, defaults, hasFilters, hasProjectFilters, projectResults, rangeLabel, removeFilter, searchParams, validRange, validate } from './search'
import type { Filters, Selection } from './types'

const selection = (filters: Partial<Filters> = {}, query = ''): Selection => ({ query, filters: { ...defaults(), ...filters } })

describe('search selection contracts', () => {
  it('creates independent defaults and accepts an unfiltered browse request', () => {
    const first = defaults(), second = defaults()
    first.conditions.push({ criterion: 'license', status: 'Met' })
    first.projects.push({ id: 1, name: 'One' })
    first.criteria.push({ id: 'license' })
    first.languages.push({ id: 'c', label: 'C' })
    expect(second.conditions).toEqual([])
    expect(second.projects).toEqual([])
    expect(second.criteria).toEqual([])
    expect(second.languages).toEqual([])
    expect(hasFilters(second)).toBe(false)
    expect(validate(selection())).toBe('')
    expect(validate(selection({}, 'sanitizer'))).toBe('')
  })

  it('preserves every selection as a repeated parameter in each facet', () => {
    const filters = {
      projects: [{ id: 234, name: 'VLC' }, { id: 9, name: 'Nine' }],
      criteria: [{ id: 'license' }, { id: 'build_reproducible' }],
      languages: [{ id: 'c++', label: 'C++' }, { id: 'python', label: 'Python' }],
    }
    const params = searchParams(selection(filters, 'audit'), 42)
    expect(params.getAll('project')).toEqual(['234', '9'])
    expect(params.getAll('criterion')).toEqual(['license', 'build_reproducible'])
    expect(params.getAll('language')).toEqual(['c++', 'python'])
    expect(params.get('q')).toBe('audit')
    expect(params.get('after')).toBe('42')
    expect(chips(selection(filters).filters).map(chip => chip.label)).toEqual(['VLC', 'Nine', 'license', 'build_reproducible', 'C++', 'Python'])
  })

  it.each(['a', 'ab', '😀😀'])('measures the minimum text in Unicode characters: %s', query => {
    expect(validate(selection({}, query))).toContain(`at least ${MIN_QUERY_LENGTH}`)
  })

  it('accepts three Unicode characters, preserves literal URL syntax, and limits long text', () => {
    expect(validate(selection({}, '😀😀😀'))).toBe('')
    expect(validate(selection({}, 'a'.repeat(MAX_QUERY_LENGTH + 1)))).toContain(`at most ${MAX_QUERY_LENGTH}`)
    const params = searchParams(selection({}, 'https://x.example/?a=1&b=2'))
    expect(params.get('q')).toBe('https://x.example/?a=1&b=2')
    expect(params.get('track')).toBe('all')
    expect(params.has('conditions')).toBe(false)
  })

  it.each<Partial<Filters>>([
    { projects: [{ id: 234, name: 'VLC' }] }, { criteria: [{ id: 'build_reproducible' }] },
    { languages: [{ id: 'c++', label: 'C++' }] }, { metal: [300, 300] }, { baseline: [0, 0] },
    { baselineAnswered: '0' }, { dateFrom: '2026-01-01' }, { metalLevel: 'none' },
  ])('permits empty response text when a filter narrows it: %j', filters => {
    expect(hasFilters(selection(filters).filters)).toBe(true)
    expect(validate(selection(filters))).toBe('')
  })

  it('serializes shared filters, scope, language and opaque cursor without losing zero bounds', () => {
    const value = selection({ projects: [{ id: 234, name: 'VLC' }], criteria: [{ id: 'OSPS-AC-01.01' }],
      languages: [{ id: '@unknown', label: 'Unknown language' }], metalLevel: 'none', baselineLevel: ['baseline-1'],
      metal: [299, 300], baseline: [0, 0], baselineAnswered: '0', includeEmpty: true,
      dateField: 'created_at', dateFrom: '2026-01-01', dateTo: '2026-11-30' })
    expect(Object.fromEntries(searchParams(value, 1739))).toEqual({
      after: '1739', q: '', metal_level: 'none', baseline_level: 'baseline-1', criterion: 'OSPS-AC-01.01',
      include_empty: '1', project: '234', language: '@unknown', gteq: '299', lteq: '300',
      baseline_gteq: '0', baseline_lteq: '0', baseline_answered: '0', date_field: 'created_at',
      date_from: '2026-01-01', date_to: '2026-11-30',
    })
  })

  it('serializes independent series levels alongside intersecting project progress', () => {
    const value = selection({ metalLevel: ['passing', 'gold'], baselineLevel: ['baseline-2', 'baseline-3'], metal: [300, 300], baseline: [200, 300] }, 'audit')
    expect(Object.fromEntries(searchParams(value))).toMatchObject({ q: 'audit', metal_level: 'passing,gold', baseline_level: 'baseline-2,baseline-3', gteq: '300', lteq: '300', baseline_gteq: '200', baseline_lteq: '300' })
    expect(searchParams(value).has('track')).toBe(false)
    expect(searchParams(selection({ metalLevel: ['gold'] })).get('baseline_level')).toBe('all')
    const excluded = selection({ metalLevel: 'none', baselineLevel: 'none' })
    expect(validate(excluded)).toBe('')
    expect(Object.fromEntries(searchParams(excluded))).toEqual({ after: '0', q: '', metal_level: 'none', baseline_level: 'none' })
  })

  it('ignores justification globally, clearing serialized text even without a project selection', () => {
    const params = searchParams(selection({ includeEmpty: true }, 'abc'))
    expect(params.get('include_empty')).toBe('1')
    expect(params.get('q')).toBe('')
    expect(params.has('project')).toBe(false)
    expect(validate(selection({ includeEmpty: true }, 'a'))).toBe('')
    expect(searchParams(selection({ projects: [{ id: 1, name: null }], includeEmpty: true })).get('include_empty')).toBe('1')
  })

  it('supports inclusive equal ranges, including exactly Gold', () => {
    for (const range of [[0, 0], [0, 1], [299, 300], [300, 300]] as [number, number][]) expect(validRange(range)).toBe(true)
    for (const range of [[-1, 0], [0, 301], [1, 0], [1.1, 2], [NaN, 2]] as [number, number][]) expect(validRange(range)).toBe(false)
    expect(validate(selection({ metal: [300, 299] }))).toContain('minimum')
    expect(validate(selection({ baseline: [301, 301] }))).toContain('minimum')
    expect(Object.fromEntries(searchParams(selection({ metal: [300, 300] })))).toMatchObject({ gteq: '300', lteq: '300' })
    expect(rangeLabel([300, 300])).toBe('300%')
    expect(rangeLabel([299, 300])).toBe('299–300%')
  })

  it('validates UTC date bounds while accepting either open bound and equal dates', () => {
    expect(validate(selection({ dateFrom: '2026-02-02', dateTo: '2026-02-01' }))).toContain('start date')
    expect(validate(selection({ dateFrom: '2026-02-02', dateTo: '2026-02-02' }))).toBe('')
    expect(searchParams(selection({ dateFrom: '2026-02-02' })).has('date_to')).toBe(false)
    expect(searchParams(selection({ dateTo: '2026-02-02' })).has('date_from')).toBe(false)
    expect(searchParams(selection({}, 'abc')).has('date_field')).toBe(false)
  })
})

describe('project intersections', () => {
  it('serializes conditions and shared filters without leaking response-only parameters', () => {
    const value = selection({ conditions: [{ criterion: 'build_reproducible', status: 'Unmet' }, { criterion: 'license', text: 'GPL' }],
      metal: [300, 300], baselineAnswered: '0', includeEmpty: true, languages: [{ id: 'c', label: 'C' }] })
    expect(projectResults(value.filters)).toBe(true)
    expect(validate(value)).toBe('')
    const params = searchParams(value)
    expect(JSON.parse(params.get('conditions')!)).toEqual(value.filters.conditions)
    expect(params.get('gteq')).toBe('300')
    expect(params.get('baseline_answered')).toBe('0')
    expect(['q', 'track', 'level', 'metal_level', 'baseline_level', 'criterion', 'include_empty'].some(key => params.has(key))).toBe(false)
  })

  it.each<Partial<Filters>>([{ criteria: [{ id: 'license' }] }, { baselineLevel: 'none' }, { metalLevel: ['passing'] }])('refuses incompatible response scope instead of silently ignoring it: %j', scope => {
    expect(validate(selection({ projectsOnly: true, metal: [300, 300], ...scope }))).toContain('response scope')
  })

  it('requires project constraints, caps conditions and validates status/text presence', () => {
    expect(validate(selection({ projectsOnly: true }, 'abc'))).toContain('response text')
    expect(validate(selection({ projectsOnly: true }))).toContain('project filter')
    expect(validate(selection({ projectsOnly: true, metal: [300, 300] }))).toBe('')
    expect(hasProjectFilters(defaults())).toBe(false)
    expect(validate(selection({ conditions: Array.from({ length: MAX_CONDITIONS + 1 }, () => ({ criterion: 'license', status: 'Met' })) }))).toContain(String(MAX_CONDITIONS))
    expect(validate(selection({ conditions: [{ criterion: '', status: 'Met' }] }))).toContain('Each condition')
    expect(validate(selection({ conditions: [{ criterion: 'license' }] }))).toContain('Each condition')
    expect(validate(selection({ conditions: [{ criterion: 'license', text: 'ab' }] }))).toContain(`between ${MIN_QUERY_LENGTH} and ${MAX_QUERY_LENGTH}`)
    expect(validate(selection({ conditions: [{ criterion: 'license', text: 'a'.repeat(MAX_QUERY_LENGTH + 1) }] }))).toContain(`between ${MIN_QUERY_LENGTH} and ${MAX_QUERY_LENGTH}`)
  })
})

describe('active-filter chips', () => {
  it('summarizes every applied constraint and uses names rather than identifiers when available', () => {
    const f = selection({ projects: [{ id: 234, name: 'VLC' }], criteria: [{ id: 'license' }], languages: [{ id: 'c', label: 'C' }],
      metalLevel: 'none', baselineLevel: ['baseline-1'], metal: [300, 300], baseline: [0, 100], baselineAnswered: '0',
      dateFrom: '2026-01-01', includeEmpty: true, projectsOnly: true }).filters
    expect(chips(f).map(c => c.label)).toEqual(['VLC', 'license', 'C', 'Exclude Metal', 'Baseline: Level 1', 'Gold', 'Baseline 0–100%',
      'No Baseline answers', 'Updated 2026-01-01 → now', 'Ignore justification', 'Projects'])
    expect(chips(selection({ projects: [{ id: 7, name: null }], metal: [99, 100], baselineLevel: 'none', baselineAnswered: '1',
      dateField: 'created_at', dateTo: '2026-11-30' }).filters).map(c => c.label)).toEqual([
      'Project 7', 'Exclude Baseline', 'Metal 99–100%', 'Has Baseline answers', 'Created any time → 2026-11-30',
    ])
  })

  it('removes coupled settings without mutating the original or discarding unrelated filters', () => {
    const f = selection({ projects: [{ id: 1, name: 'Test' }], includeEmpty: true, metalLevel: 'none', baselineLevel: ['baseline-1'],
      dateFrom: '2026-01-01', dateTo: '2026-11-30', languages: [{ id: 'c', label: 'C' }] }).filters
    expect(removeFilter(f, 'projects')).toMatchObject({ projects: [], includeEmpty: true, languages: f.languages })
    expect(removeFilter(f, 'metalLevel')).toMatchObject({ metalLevel: 'all', baselineLevel: ['baseline-1'] })
    expect(removeFilter(f, 'baselineLevel')).toMatchObject({ metalLevel: 'none', baselineLevel: 'all' })
    expect(removeFilter(f, 'dateFrom')).toMatchObject({ dateFrom: '', dateTo: '' })
    expect(removeFilter(f, 'languages').languages).toEqual([])
    expect(f.includeEmpty).toBe(true)
  })
})

describe('category response scope', () => {
  it('preserves category unions alongside criteria, series, pagination and empty responses', () => {
    const filters = { categories: ['Basics', 'Access Control'], criteria: [{ id: 'license' }], metalLevel: ['gold'] as ['gold'], includeEmpty: true }
    const params = searchParams(selection(filters), 77)
    expect(params.getAll('category')).toEqual(['Basics', 'Access Control'])
    expect(params.get('criterion')).toBe('license')
    expect(params.get('metal_level')).toBe('gold')
    expect(params.get('include_empty')).toBe('1')
    expect(params.get('after')).toBe('77')
    expect(hasFilters(selection({ categories: ['Basics'] }).filters)).toBe(true)
    expect(chips(selection(filters).filters)).toContainEqual({ key: 'categories', label: 'Access Control' })
    expect(removeFilter(selection(filters).filters, 'categories')).toMatchObject({ categories: [], criteria: filters.criteria })
    expect(defaults().categories).toEqual([])
  })
  it('rejects categories in project matching', () => {
    expect(validate(selection({ projectsOnly: true, categories: ['Basics'], metal: [300, 300] }))).toContain('response scope')
    expect(searchParams(selection({ projectsOnly: true, categories: ['Basics'] })).has('category')).toBe(false)
  })
})

 it('labels qualified categories without conflating shared names', () => {
  expect(categoryLabel('metal:Quality')).toBe('Metal: Quality')
  expect(categoryLabel('baseline:Quality')).toBe('Baseline: Quality')
  expect(categoryLabel('Basics')).toBe('Basics')
  const filters = selection({ categories: ['metal:Quality', 'baseline:Quality'] }).filters
  expect(chips(filters).map(chip => chip.label)).toEqual(['Metal: Quality', 'Baseline: Quality'])
  expect(searchParams({ query: '', filters }).getAll('category')).toEqual(['metal:Quality', 'baseline:Quality'])
})

describe('response status and group filters', () => {
  it('serializes statuses as an OR facet alongside other response filters', () => {
    const value = selection({ statuses: ['Unmet', '?'], criteria: [{ id: 'test' }], includeEmpty: true })
    expect(searchParams(value).getAll('status')).toEqual(['Unmet', '?'])
    expect(searchParams(value).get('criterion')).toBe('test')
    expect(searchParams(value).get('include_empty')).toBe('1')
    expect(hasFilters(value.filters)).toBe(true)
    expect(chips(value.filters)).toContainEqual({ key: 'statuses', label: 'Answer: Unmet, ?' })
    expect(removeFilter(value.filters, 'statuses')).toMatchObject({ statuses: [], criteria: value.filters.criteria, includeEmpty: true })
    expect(defaults().statuses).toEqual([])
    expect(validate(selection({ projectsOnly: true, projects: [{ id: 1, name: null }], statuses: ['Met'] }))).toContain('response scope')
    expect(searchParams(selection({ projectsOnly: true, statuses: ['Met'] })).has('status')).toBe(false)
  })

  it('keeps an exact group in compact search parameters and clears it independently', () => {
    const responseGroup = { study: 'requirements', level: 'silver', remaining: 3, criterion: 'access_continuity', generation: 'a'.repeat(64) } as const
    const value = selection({ responseGroup, statuses: ['Unmet'], criteria: [{ id: 'access_continuity' }] })
    expect(Object.fromEntries(searchParams(value))).toMatchObject({ response_group: 'requirements', group_level: 'silver', group_remaining: '3', group_criterion: 'access_continuity', group_generation: 'a'.repeat(64), status: 'Unmet' })
    expect(chips(value.filters)).toContainEqual({ key: 'responseGroup', label: 'Silver · 1–3 left · access_continuity' })
    expect(hasFilters(selection({ responseGroup }).filters)).toBe(true)
    expect(removeFilter(value.filters, 'responseGroup')).toMatchObject({ responseGroup: null, statuses: ['Unmet'], criteria: [{ id: 'access_continuity' }] })
    expect(defaults().responseGroup).toBeNull()
    expect(validate(selection({ responseGroup, projectsOnly: true, projects: [{ id: 1, name: null }] }))).toContain('response scope')
    expect(searchParams(selection({ responseGroup, projectsOnly: true })).has('response_group')).toBe(false)
  })
})
