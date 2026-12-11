import { describe, expect, it } from 'vitest'
import { changeAdvanced, normalizeAdvanced, requirementPairs } from './advanced-filters'
import { defaults, hasFilters, searchParams, validate } from './search'
import { readSharedSearch, sharedSearchHash } from './search-sharing'
import type { AdvancedFilters } from './types'

const expectedRequirementPairs = [
  ['na_allowed', 'na_justification_required'],
  ['met_justification_required', 'met_url_required'],
] as const

describe('advanced response filters', () => {
  it('defines both criterion implications in the broader-to-stronger direction', () => {
    expect(requirementPairs).toEqual(expectedRequirementPairs)
  })

  it.each<AdvancedFilters>([
    { received_points: 'yes' }, { received_points: 'no' },
    { received_points: 'no', justification_present: 'no' },
    { received_points: 'yes', justification_present: 'yes', justification_length: 'yes', justification_url: 'no' },
    { justification_present: 'no' }, { justification_present: 'yes' },
    { justification_present: 'yes', justification_length: 'no' },
    { justification_present: 'yes', justification_length: 'yes' },
    { justification_present: 'yes', justification_length: 'yes', justification_url: 'no' },
    { justification_present: 'yes', justification_length: 'yes', justification_url: 'yes' },
    { na_allowed: 'no', na_justification_required: 'no', met_justification_required: 'yes', met_url_required: 'no' },
  ])('preserves descriptive constraints in API and shared searches: %j', advanced => {
    const selection = { query: '', filters: { ...defaults(), advanced } }
    expect(hasFilters(selection.filters)).toBe(true)
    expect(validate(selection)).toBe('')
    const params = searchParams(selection, 37)
    for (const [key, value] of Object.entries(advanced)) expect(params.get(key)).toBe(value === 'yes' ? '1' : '0')
    expect(params.get('after')).toBe('37')
    expect(readSharedSearch(sharedSearchHash(selection))?.filters.advanced).toEqual(advanced)
    expect(validate({ ...selection, filters: { ...selection.filters, projectsOnly: true } })).toContain('response scope')
  })

  it('clears hidden descendants and omits Any', () => {
    expect(normalizeAdvanced({ justification_present: 'no', justification_length: 'yes', justification_url: 'yes', na_allowed: 'any' })).toEqual({ justification_present: 'no' })
    expect(normalizeAdvanced({ justification_present: 'yes', justification_length: 'no', justification_url: 'no' })).toEqual({ justification_present: 'yes', justification_length: 'no' })
    expect(normalizeAdvanced()).toEqual({})
    expect(searchParams({ query: '', filters: { ...defaults(), advanced: { na_allowed: 'any' } } }).has('na_allowed')).toBe(false)
  })

  it('keeps received points independent of answer status, text, and justification choices', () => {
    const selection = { query: 'security', filters: { ...defaults(), statuses: ['Met'] as ['Met'], metalLevel: ['silver'] as ['silver'], baselineLevel: 'none' as const,
      advanced: { received_points: 'no' as const } } }
    const params = searchParams(selection)
    expect(params.get('received_points')).toBe('0')
    expect(params.getAll('status')).toEqual(['Met'])
    expect(params.get('q')).toBe('security')
    expect(readSharedSearch(sharedSearchHash(selection))).toEqual(selection)
    expect(changeAdvanced({ received_points: 'no' }, 'justification_present', 'no')).toEqual({ received_points: 'no', justification_present: 'no' })
    expect(changeAdvanced({ received_points: 'yes', justification_present: 'no' }, 'received_points', 'any')).toEqual({ justification_present: 'no' })
    expect(searchParams({ query: '', filters: { ...defaults(), advanced: { received_points: 'any' } } }).has('received_points')).toBe(false)
    expect(() => readSharedSearch('#responses?search=1&conditions=[]&project=1&received_points=0')).toThrow('Do not mix project conditions and response filters.')
  })

  it('restores the justification scope of earlier links', () => {
    const selection = readSharedSearch('#responses?search=1&q=security&track=all')!
    expect(selection.filters.advanced).toEqual({ justification_present: 'yes' })
    expect(searchParams(selection).get('justification_present')).toBe('1')
  })

  it('makes explicit justification choices authoritative over legacy include_empty', () => {
    const selection = readSharedSearch('#responses?search=1&include_empty=0&justification_present=0')!
    expect(selection.filters.includeEmpty).toBe(true)
    expect(searchParams(selection).get('include_empty')).toBe('1')
    expect(searchParams(selection).get('justification_present')).toBe('0')
  })

  it.each(['justification_url=0', 'justification_present=0&justification_length=1', 'na_allowed=yes', 'received_points=yes', 'received_points=1&received_points=0', 'q=security&justification_present=0'])('rejects invalid or hidden shared constraints: %s', params => {
    expect(() => readSharedSearch(`#responses?search=1&include_empty=1&${params}`)).toThrow()
  })
})

// All nine prior pairs and all six edits: the latest choice wins and no reverse implication is invented.
describe.each(expectedRequirementPairs)('%s / %s requirement relations', (broader, stronger) => {
  const choices = ['any', 'yes', 'no'] as const
  for (const b of choices) for (const s of choices) {
    for (const key of [broader, stronger]) for (const value of choices) {
      it(`${b}/${s}, then ${key}=${value}`, () => {
        const current: AdvancedFilters = { [broader]: b, [stronger]: s, justification_present: 'no' }
        const result = changeAdvanced(current, key, value)
        const actualB = result[broader] || 'any', actualS = result[stronger] || 'any'
        expect(result.justification_present).toBe('no')
        expect(result[key] || 'any').toBe(value)
        if (key === stronger && value === 'yes') expect(actualB).toBe('yes')
        if (key === broader && value === 'no') expect(actualS).toBe('no')
        if (key === broader && value === 'yes') expect(actualS).toBe(s)
        if (key === stronger && value === 'no') expect(actualB).toBe(b)
        if (key === broader && value === 'any') expect(actualS).toBe(s === 'yes' ? 'any' : s)
        if (key === stronger && value === 'any') expect(actualB).toBe(b === 'no' ? 'any' : b)
      })
    }
  }

  it('infers implied selections when restoring a link', () => {
    const yes = readSharedSearch(`#responses?search=1&include_empty=1&${stronger}=1`)!
    expect(yes.filters.advanced).toEqual({ [broader]: 'yes', [stronger]: 'yes' })
    const no = readSharedSearch(`#responses?search=1&include_empty=1&${broader}=0`)!
    expect(no.filters.advanced).toEqual({ [broader]: 'no', [stronger]: 'no' })
    expect(() => readSharedSearch(`#responses?search=1&include_empty=1&${broader}=0&${stronger}=1`)).toThrow(/conflict/)
    expect(validate({ query: '', filters: { ...defaults(), advanced: { [broader]: 'no', [stronger]: 'yes' } } })).toContain('conflict')
  })
})
