import { describe, expect, it } from 'vitest'
import { reactive } from 'vue'
import { useExplorer } from './useExplorer'
import { defaults, searchParams, validate } from './search'
import { requirementResponseSearch } from './finding-response-search'
import { sharedSearchHash } from './search-sharing'

const vlc = { id: 234, name: 'VLC', repo_url: 'https://example.test/vlc' }
const criterion = { id: 'build_reproducible' }

describe('explorer transitions', () => {
  it.each([false, true])('keeps a reusable search unchanged after refining and reopening it (reactive: %s)', reactiveSource => {
    const original = requirementResponseSearch({ level: 'baseline-3', mode: 'remaining', value: 1, criteria_count: 21 }, 'osps_qa_07_01')
    const source = reactiveSource ? reactive(original) : original
    const originalHash = sharedSearchHash(source)
    const e = useExplorer()
    e.restore(source)
    e.filterProject(vlc)
    e.filterCriterion(criterion)
    e.filters.value.baseline![0] = 200
    expect(sharedSearchHash(source)).toBe(originalHash)
    e.reset()
    e.restore(source)
    expect(sharedSearchHash(e.selection.value)).toBe(originalHash)
    expect(e.filters.value.projects).toEqual([])
    expect(e.filters.value.criteria).toEqual([{ id: 'OSPS-QA-07.01' }])
    expect(e.filters.value.baseline).toEqual([295, 295])
    expect(e.filters.value.baselineLevel).toEqual(['baseline-3'])
  })

  it('restores a complete shared selection without UI transition handlers clearing its scope', () => {
    const e = useExplorer()
    e.find('projects'); e.changeInput('unfinished lookup')
    const filters = { ...defaults(), criteria: [{ id: 'build_reproducible' }], metalLevel: ['gold'] as ['gold'], metal: [200, 300] as [number, number] }
    e.restore({ query: 'reproducible builds', filters })
    expect(e.selection.value).toEqual({ query: 'reproducible builds', filters })
    expect(e.input.value).toBe('reproducible builds')
    expect(e.target.value).toBe('responses')
    e.restore({ query: '', filters: { ...defaults(), conditions: [{ criterion: 'license', status: 'Met' }] } })
    expect(e.target.value).toBe('projects')
    expect(e.input.value).toBe('')
    expect(e.filters.value.conditions).toHaveLength(1)
  })

  it('opens current responses for a language and highest badge without unrelated constraints', () => {
    const e = useExplorer()
    e.changeInput('old text'); e.filterProject(vlc)
    e.openLanguageResponses({ language: { id: 'shell', label: 'Shell' }, level: 'silver' })
    expect(e.filters.value).toEqual({ ...defaults(), languages: [{ id: 'shell', label: 'Shell' }], metal: [200, 299] })
    expect(e.query.value).toBe('')
    expect(e.input.value).toBe('')
    expect(e.target.value).toBe('responses')
    expect(Object.fromEntries(searchParams(e.selection.value))).toMatchObject({ language: 'shell', gteq: '200', lteq: '299' })
    expect(validate(e.selection.value)).toBe('')
  })

  it('opens an exact finding group with all recorded answers and no unrelated search constraints', () => {
    const e = useExplorer()
    e.changeInput('old text'); e.filterProject(vlc)
    const group = { study: 'requirements' as const, level: 'silver' as const, remaining: 1 as const, criterion: 'access_continuity', generation: 'a'.repeat(64) }
    e.openResponseGroup(group)
    expect(e.filters.value).toEqual({ ...defaults(), responseGroup: group, criteria: [{ id: 'access_continuity' }],
      metalLevel: ['silver'], baselineLevel: 'none', includeEmpty: true })
    expect(e.query.value).toBe('')
    expect(e.input.value).toBe('')
    expect(e.target.value).toBe('responses')
    e.remove('responseGroup')
    expect(e.filters.value.responseGroup).toBeNull()
    expect(e.filters.value.criteria).toEqual([{ id: 'access_continuity' }])
    expect(e.filters.value.metalLevel).toEqual(['silver'])
  })

  it('adds multiple selections without replacing or duplicating prior selections', () => {
    const e = useExplorer()
    const other = { id: 9, name: 'Nine' }
    const language = { id: 'python', label: 'Python' }
    e.filterProject(vlc); e.filterProject(other); e.filterProject(vlc)
    e.filterCriterion(criterion); e.filterCriterion({ id: 'license' }); e.filterCriterion(criterion)
    e.choose({ id: language.id, label: language.label, language })
    e.choose({ id: language.id, label: language.label, language })
    e.choose({ id: 'c', label: 'C', language: { id: 'c', label: 'C' } })
    expect(e.filters.value.projects).toEqual([vlc, other])
    expect(e.filters.value.criteria).toEqual([criterion, { id: 'license' }])
    expect(e.filters.value.languages).toEqual([language, { id: 'c', label: 'C' }])
  })

  it('lets the latest action resolve no-justification and search conflicts', () => {
    const e = useExplorer()
    e.changeInput('timestamps'); e.filterProject(vlc)
    e.updateFilters({ ...e.filters.value, advanced: { justification_present: 'no', met_url_required: 'yes' } })
    expect(e.query.value).toBe('')
    expect(e.input.value).toBe('')
    e.changeInput('a')
    expect(e.query.value).toBe('a')
    expect(e.filters.value.advanced).toEqual({ met_justification_required: 'yes', met_url_required: 'yes' })
    expect(e.filters.value.projects).toEqual([vlc])
    expect(validate(e.selection.value)).toContain('at least')
    e.changeInput('review')
    expect(searchParams(e.selection.value).get('q')).toBe('review')
    e.updateFilters({ ...e.filters.value, advanced: { justification_present: 'yes', justification_length: 'yes', justification_url: 'no' } })
    expect(e.query.value).toBe('review')
    expect(e.filters.value.advanced?.justification_url).toBe('no')
  })

  it('returns to response results when selecting no justification', () => {
    const e = useExplorer()
    e.updateFilters({ ...e.filters.value, conditions: [{ criterion: 'license', status: 'Met' }] })
    e.updateFilters({ ...e.filters.value, advanced: { justification_present: 'no' } })
    expect(e.isProjects.value).toBe(false)
    expect(e.filters.value.conditions).toEqual([])
    expect(e.target.value).toBe('responses')
    expect(validate(e.selection.value)).toBe('')
  })

  it('keeps response text separate from lookup text and restores it after selecting a project', () => {
    const e = useExplorer()
    e.changeInput('timestamps'); e.find('projects'); e.changeInput('vlc')
    expect(e.query.value).toBe('timestamps')
    e.choose({ id: vlc.id, label: vlc.name, project: vlc })
    expect(e.input.value).toBe('timestamps')
    expect(e.target.value).toBe('responses')
    expect(Object.fromEntries(searchParams(e.selection.value))).toMatchObject({ q: 'timestamps', project: '234' })
  })

  it('preserves unrelated filters when choosing languages or criteria', () => {
    const e = useExplorer()
    e.changeInput('review'); e.find('languages')
    const language = { id: 'c++', label: 'C++' }
    e.choose({ id: language.id, label: language.label, language })
    e.filters.value.metalLevel = 'none'; e.filters.value.baselineLevel = ['baseline-2']
    e.find('criteria'); e.choose({ id: criterion.id, label: criterion.id, criterion })
    expect(e.filters.value).toMatchObject({ languages: [language], criteria: [criterion], metalLevel: 'all', baselineLevel: 'all' })
    expect(e.input.value).toBe('review')
  })

  it('switches explicitly back to response search without leaving incompatible conditions', () => {
    const e = useExplorer()
    e.updateFilters({ ...e.filters.value, conditions: [{ criterion: criterion.id, status: 'Met' }] }); e.find('responses'); e.changeInput('review')
    expect(e.isProjects.value).toBe(false)
    expect(validate(e.selection.value)).toBe('')
  })

  it('browses a whole assessment and resets existing filters', () => {
    const e = useExplorer()
    e.changeInput('timestamps'); e.filters.value.languages = [{ id: 'python', label: 'Python' }]
    e.browse(vlc)
    expect(e.filters.value).toEqual({ ...defaults(), projects: [vlc] })
    expect(e.input.value).toBe(''); expect(e.query.value).toBe('')
  })

  it('clears project conditions back to response search', () => {
    const e = useExplorer()
    e.filterProject(vlc)
    e.updateFilters({ ...e.filters.value, conditions: [{ criterion: criterion.id, status: 'Met' }] })
    e.clearFilters()
    expect(e.filters.value).toEqual(defaults())
    expect(e.isProjects.value).toBe(false)
    expect(e.target.value).toBe('responses')
    expect(e.input.value).toBe(e.query.value)
  })
})

it('keeps category filtering when selecting criteria and clears it with all filters', () => {
  const e = useExplorer()
  e.updateFilters({ ...e.filters.value, categories: ['Basics'] })
  e.filterCriterion({ id: 'license' })
  expect(e.filters.value.categories).toEqual(['Basics'])
  expect(validate(e.selection.value)).toBe('')
  e.clearFilters()
  expect(e.filters.value.categories).toEqual([])
})

it('returns project-card criterion selections to response filtering without losing project constraints', () => {
  const e = useExplorer()
  e.updateFilters({ ...defaults(), projects: [vlc], conditions: [{ criterion: 'license', status: 'Met' }] })
  e.filterCriterion(criterion)
  expect(e.filters.value).toMatchObject({ projects: [vlc], criteria: [criterion], conditions: [], projectsOnly: false })
  expect(e.isProjects.value).toBe(false)
  expect(e.target.value).toBe('responses')
  expect(validate(e.selection.value)).toBe('')
})
