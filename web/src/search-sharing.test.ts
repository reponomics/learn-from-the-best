import { describe, expect, it } from 'vitest'
import { defaults, searchParams } from './search'
import { responseGroupHash } from './response-selection'
import { languageResponseHash } from './language-response-selection'
import { readSharedSearch, sharedSearchHash } from './search-sharing'
import type { Filters, Selection } from './types'

const selection = (filters: Partial<Filters> = {}, query = ''): Selection => ({ query, filters: { ...defaults(), ...filters } })
const link = (values: Record<string, string>) => `#responses?${new URLSearchParams({ search: '1', ...values })}`
function restored(value: Selection): Selection {
  const result = readSharedSearch(sharedSearchHash(value))!
  expect([...searchParams(result)]).toEqual([...searchParams(value)])
  return result
}

describe('shared searches', () => {
  it.each([null, [200, 300]] as const)('restores a text and criterion search, with progress %j', metal => {
    const value = selection({ criteria: [{ id: 'build_reproducible' }], metalLevel: ['gold'], metal: metal ? [...metal] : null }, 'reproducible builds')
    const result = restored(value)
    expect(result.query).toBe('reproducible builds')
    expect(result.filters).toEqual(value.filters)
    expect(sharedSearchHash(value)).toContain('q=reproducible+builds')
    expect(sharedSearchHash(value)).not.toContain('after=')
  })

  it('preserves intersecting filter families and repeated facets', () => {
    const value = selection({
      projects: [{ id: 123, name: 'Untrusted label', repo_url: 'javascript:alert(1)' }, { id: 456, name: null }],
      criteria: [{ id: 'license' }, { id: 'OSPS-AC-01.01' }], categories: ['metal:Basics', 'baseline:Access Control'],
      languages: [{ id: 'c++', label: 'C++' }, { id: '@unknown', label: 'Unknown language' }],
      statuses: ['Met', 'Unmet', 'N/A', '?', 'No status'], metalLevel: ['passing', 'gold'], baselineLevel: ['baseline-2'],
      metal: [0, 300], baseline: [100, 200], baselineAnswered: '0', dateField: 'created_at',
      dateFrom: '2024-02-29', dateTo: '2026-12-07',
    }, 'C++ & 100% #review = 😀')
    const result = restored(value)
    expect(result.filters.projects).toEqual([{ id: 123, name: null }, { id: 456, name: null }])
    expect(result.filters.languages).toEqual([{ id: 'c++', label: 'c++' }, { id: '@unknown', label: 'Unknown language' }])
    expect(sharedSearchHash(value)).not.toMatch(/Untrusted|javascript/)
  })

  it.each<Partial<Filters>>([
    {}, { metalLevel: 'none', baselineLevel: 'none' }, { baselineLevel: 'all', metalLevel: ['silver'] },
    { dateTo: '2026-12-07' }, { dateFrom: '2026-12-07' }, { dateFrom: '2026-12-07', dateTo: '2026-12-07' },
    { includeEmpty: true }, { baselineAnswered: '1' }, { languages: [{ id: '@none', label: 'No implementation language' }] },
  ])('restores default and boundary selections: %j', filters => {
    expect(restored(selection(filters)).filters).toEqual(selection(filters).filters)
  })

  it('keeps omitted ranges distinct from explicit full and zero ranges', () => {
    expect(restored(selection()).filters.metal).toBeNull()
    expect(restored(selection({ metal: [0, 300], baseline: [0, 0] })).filters).toMatchObject({ metal: [0, 300], baseline: [0, 0] })
  })

  it('preserves ordered project conditions and empty conditions for project-only filters', () => {
    const value = selection({
      conditions: [{ criterion: 'license', status: 'Met' }, { criterion: 'build_reproducible', text: 'reproducible builds' }, { criterion: 'test_policy', status: '?', text: '' }],
      metal: [200, 300], projects: [{ id: 3, name: 'Three' }], languages: [{ id: 'c++', label: 'C++' }],
    })
    const result = restored(value)
    expect(result.filters.conditions).toEqual(value.filters.conditions)
    expect(result.filters.projectsOnly).toBe(true)
    expect(restored(selection({ projectsOnly: true, baselineAnswered: '0' })).filters.projectsOnly).toBe(true)
  })

  it('preserves response-group identity and additional refinements', () => {
    const responseGroup = { study: 'requirements' as const, level: 'gold' as const, remaining: 3 as const, criterion: 'build_reproducible', generation: 'a'.repeat(64) }
    expect(restored(selection({ responseGroup, criteria: [{ id: 'build_reproducible' }], metalLevel: ['gold'], baselineLevel: 'none', statuses: ['Unmet'], includeEmpty: true })).filters.responseGroup).toEqual(responseGroup)
    expect(readSharedSearch(responseGroupHash(responseGroup))).toBeNull()
  })

  it.each(['#findings', '#responses', '', '#unknown'])('leaves ordinary routes to their existing handlers: %s', hash => {
    expect(readSharedSearch(hash)).toBeNull()
  })

  it('leaves legacy language links alone', () => {
    expect(readSharedSearch(languageResponseHash({ language: { id: 'c++', label: 'C++' }, level: 'gold' }))).toBeNull()
  })

  it.each(['😀😀😀', 'é% + & # / =', '<img src=x onerror=alert(1)>', "x'); DROP TABLE projects; --", 'a'.repeat(200)])('preserves literal text safely: %s', query => {
    expect(restored(selection({}, query)).query).toBe(query)
  })

  it('accepts six Unicode conditions beyond the ordinary page query-string limit', () => {
    const value = selection({ conditions: Array.from({ length: 6 }, () => ({ criterion: '😀'.repeat(100), text: '😀'.repeat(200) })) })
    expect(sharedSearchHash(value).length).toBeGreaterThan(4096)
    expect(restored(value).filters.conditions).toHaveLength(6)
  })
})

describe('untrusted search links', () => {
  it.each<Record<string, string>>([
    { search: '2' }, { q: 'ab' }, { q: 'a'.repeat(201) }, { q: '\0abc' }, { criterion: '' }, { criterion: 'x'.repeat(101) },
    { language: '' }, { language: 'x'.repeat(201) }, { category: ' ' }, { category: 'x'.repeat(201) },
    { status: '3' }, { project: '-1' }, { project: '0' }, { project: '1.5' }, { project: '1e2' }, { project: '9007199254740992' },
    { metal_level: 'platinum' }, { metal_level: 'gold,gold' }, { baseline_level: 'gold' }, { metal_level: '' },
    { track: 'metal' }, { track: 'all', metal_level: 'gold' }, { include_empty: 'true' }, { include_empty: '1', q: 'reproducible builds' },
    { gteq: '0' }, { lteq: '300' }, { gteq: '-1', lteq: '300' }, { gteq: '200', lteq: '100' },
    { baseline_gteq: '0', baseline_lteq: '301' }, { gteq: '1.5', lteq: '2' }, { baseline_answered: 'yes' }, { baseline_answered: '' },
    { date_from: '2026-02-29' }, { date_from: '0000-01-01' }, { date_from: '2026-13-01' }, { date_from: '2026-1-01' },
    { date_field: 'updated_at' }, { date_field: 'drop_table', date_to: '2026-12-07' }, { date_from: '2026-12-08', date_to: '2026-12-07' },
    { after: '30' }, { evil: 'true' }, { response_group: 'requirements' }, { group_level: 'gold' },
  ])('rejects malformed filters without discarding them: %j', values => {
    expect(() => readSharedSearch(link(values))).toThrow()
  })

  it.each(['q=abc&q=def', 'search=1', 'gteq=1&gteq=2&lteq=3', 'conditions=%5B%5D&conditions=%5B%5D'])('rejects repeated singleton parameters: %s', extra => {
    expect(() => readSharedSearch(`#responses?search=1&${extra}`)).toThrow(/once/)
  })

  it.each(['%ZZ', '%', '%C0%AF', '%ED%A0%80'])('rejects malformed percent encoding: %s', value => {
    expect(() => readSharedSearch(`#responses?search=1&q=${value}`)).toThrow(/encoding/)
  })

  it.each([
    'null', '{}', '[null]', '[[]]', '[1]', '[{}]', '[{"criterion":"license"}]',
    '[{"criterion":2,"status":"Met"}]', '[{"criterion":"license","status":"wrong"}]',
    '[{"criterion":"license","text":2}]', '[{"criterion":"license","text":"ab"}]',
    '[{"criterion":"license","text":"\\ud800"}]', '[{"criterion":"license","status":"Met","__proto__":{}}]',
    JSON.stringify(Array.from({ length: 7 }, () => ({ criterion: 'license', status: 'Met' }))), '[',
  ])('rejects malformed project conditions: %s', conditions => {
    expect(() => readSharedSearch(link({ conditions }))).toThrow()
  })

  it('rejects empty project queries and response/project mode mixtures', () => {
    expect(() => readSharedSearch(link({ conditions: '[]' }))).toThrow(/project filter/)
    expect(() => readSharedSearch(link({ conditions: '[]', project: '1', q: '' }))).toThrow(/mix/)
  })

  it('rejects huge fragments before decoding them', () => {
    expect(() => readSharedSearch(`#responses?search=1&q=${'x'.repeat(32768)}`)).toThrow(/too long/)
  })

  it('enforces the API bound including room for pagination', () => {
    const params = new URLSearchParams({ search: '1', q: 'reproducible builds' })
    while (params.toString().length < 4090) params.append('criterion', 'license')
    expect(() => readSharedSearch(`#responses?${params}`)).toThrow(/too large/)
    expect(() => sharedSearchHash(selection({ criteria: Array.from({ length: 500 }, () => ({ id: 'license' })) }))).toThrow(/too large/)
  })

  it('bounds project API requests too', () => {
    const value = selection({ conditions: Array.from({ length: 6 }, () => ({ criterion: '😀'.repeat(100), text: '😀'.repeat(200) })), languages: Array.from({ length: 4 }, () => ({ id: '😀'.repeat(100), label: 'Long' })) })
    expect(() => sharedSearchHash(value)).toThrow(/too large/)
  })

  it.each<Selection>([
    selection({}, 'ab'), selection({}, '\ud800ab'), selection({ criteria: [{ id: '\ud800' }] }),
    selection({ languages: [{ id: '\ud800', label: 'Broken' }] }), selection({ categories: ['\ud800'] }),
    selection({ conditions: [{ criterion: 'license', text: '\ud800aa' }] }), selection({ includeEmpty: true }, 'abc'),
  ])('rejects invalid edits before serialization changes them: %j', value => {
    expect(() => sharedSearchHash(value)).toThrow()
  })
})
