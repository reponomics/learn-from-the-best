import { describe, expect, it } from 'vitest'
import { defaults } from './search'
import { languageResponseFromFilters, languageResponseFromHash, languageResponseHash, languageResponseRange, type LanguageResponseSelection } from './language-response-selection'

const selection: LanguageResponseSelection = { language: { id: 'c++', label: 'C++' }, level: 'gold' }

describe('language response links', () => {
  it('round-trips recorded labels without treating punctuation as URL syntax', () => {
    expect(languageResponseFromHash(languageResponseHash(selection))).toEqual(selection)
    const unusual = { ...selection, language: { id: 'java (backend) & shell', label: 'Java (backend) & Shell' } }
    expect(languageResponseFromHash(languageResponseHash(unusual))).toEqual(unusual)
  })

  it('rejects incomplete, duplicate, oversized, ambiguous and unknown selections', () => {
    for (const hash of ['#responses', '#findings/languages', '#responses?language=shell&badge=gold',
      `${languageResponseHash(selection)}&language=python`, `${languageResponseHash(selection)}&q=review`,
      `${languageResponseHash(selection)}&response_group=requirements`]) {
      expect(languageResponseFromHash(hash)).toBeNull()
    }
    for (const [key, value] of [['language', ''], ['language', ' '], ['language', 'x'.repeat(201)], ['language', 'c\0'],
      ['language_label', ''], ['language_label', 'x'.repeat(201)], ['badge', 'baseline-1'], ['badge', '__proto__']]) {
      const params = new URLSearchParams(languageResponseHash(selection).split('?')[1]); params.set(key!, value!)
      expect(languageResponseFromHash(`#responses?${params}`)).toBeNull()
    }
  })

  it('uses disjoint highest-badge intervals and copies their bounds', () => {
    expect(languageResponseRange('passing')).toEqual([100, 199])
    expect(languageResponseRange('silver')).toEqual([200, 299])
    expect(languageResponseRange('gold')).toEqual([300, 300])
    languageResponseRange('gold')[0] = 0
    expect(languageResponseRange('gold')).toEqual([300, 300])
  })

  it('derives links from the current language and exact badge filters', () => {
    const filters = { ...defaults(), languages: [selection.language], metal: languageResponseRange('gold') }
    expect(languageResponseFromFilters(filters)).toEqual(selection)
    expect(languageResponseFromFilters({ ...filters, metal: [100, 199] })).toEqual({ ...selection, level: 'passing' })
    expect(languageResponseFromFilters({ ...filters, metal: [200, 299] })).toEqual({ ...selection, level: 'silver' })
    expect(languageResponseFromFilters({ ...filters, languages: [] })).toBeNull()
    expect(languageResponseFromFilters({ ...filters, languages: [selection.language, { id: 'shell', label: 'Shell' }] })).toBeNull()
    expect(languageResponseFromFilters({ ...filters, metal: null })).toBeNull()
    expect(languageResponseFromFilters({ ...filters, metal: [100, 300] })).toBeNull()
  })
})
