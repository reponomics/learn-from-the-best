import { describe, expect, it } from 'vitest'
import { normalizeAdvanced } from './advanced-filters'
import { defaults, hasFilters, searchParams, validate } from './search'
import { readSharedSearch, sharedSearchHash } from './search-sharing'
import type { AdvancedFilters } from './types'

describe('advanced response filters', () => {
  it.each<AdvancedFilters>([
    { justification_present: 'no' }, { justification_present: 'yes' },
    { justification_present: 'yes', justification_length: 'no' },
    { justification_present: 'yes', justification_length: 'yes' },
    { justification_present: 'yes', justification_length: 'yes', justification_url: 'no' },
    { justification_present: 'yes', justification_length: 'yes', justification_url: 'yes' },
    { na_allowed: 'no', na_justification_required: 'yes', met_justification_required: 'yes', met_url_required: 'no' },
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

  it.each(['justification_url=0', 'justification_present=0&justification_length=1', 'na_allowed=yes', 'q=security&justification_present=0'])('rejects invalid or hidden shared constraints: %s', params => {
    expect(() => readSharedSearch(`#responses?search=1&include_empty=1&${params}`)).toThrow()
  })
})
