import { describe, expect, it } from 'vitest'
import { missingUrlResponseSearch, languageResponseSearch, languageResponseSearchHash, requirementResponseSearch } from './finding-response-search'
import { searchParams } from './search'
import { readSharedSearch, sharedSearchHash } from './search-sharing'

describe('Findings shared searches', () => {
  it.each([
    ['passing', [0, 99]], ['silver', [100, 199]], ['gold', [200, 299]],
  ] as const)('shares missing URLs for %s using ordinary answer and justification filters', (level, metal) => {
    const selection = missingUrlResponseSearch(level, 'report_process')
    const hash = sharedSearchHash(selection)
    expect(readSharedSearch(hash)).toEqual(selection)
    expect(selection.filters).toMatchObject({
      statuses: ['Met'], baselineLevel: 'none', metalLevel: [level], metal,
      criteria: [{ id: 'report_process' }], responseGroup: null,
      advanced: { met_justification_required: 'yes', met_url_required: 'yes', justification_present: 'yes', justification_length: 'yes', justification_url: 'no' },
    })
    const params = searchParams(selection)
    expect(params.get('status')).toBe('Met')
    expect(params.get('met_url_required')).toBe('1')
    expect(params.get('justification_url')).toBe('0')
    expect(params.get('justification_length')).toBe('1')
    expect(params.get('gteq')).toBe(String(metal[0]))
    expect(params.get('lteq')).toBe(String(metal[1]))
    expect(hash).not.toMatch(/generation|response_group|group_/)
  })

  it.each([
    ['passing', 67, 1, [99, 99]], ['passing', 67, 3, [96, 99]], ['passing', 67, 5, [93, 99]],
    ['silver', 55, 1, [198, 198]], ['silver', 55, 3, [195, 198]], ['silver', 55, 5, [191, 198]],
    ['gold', 23, 1, [296, 296]], ['gold', 23, 3, [287, 296]], ['gold', 23, 5, [278, 296]],
    ['passing', 40, 1, [98, 98]], // 97.5 rounds up, matching the scoring rule.
  ] as const)('converts %s with %s criteria and up to %s remaining into ordinary progress filters', (level, count, remaining, metal) => {
    const opened = requirementResponseSearch({ level, criteria_count: count, mode: 'remaining', value: remaining }, 'access_continuity')
    const hash = sharedSearchHash(opened)
    const restored = readSharedSearch(hash)!
    expect(restored).toEqual(opened)
    expect(restored.filters).toMatchObject({ responseGroup: null, criteria: [{ id: 'access_continuity' }],
      metalLevel: [level], baselineLevel: 'none', includeEmpty: true, metal })
    expect(hash).not.toMatch(/response_group|group_|generation/)
    restored.filters.advanced = { justification_present: 'yes', justification_length: 'yes', justification_url: 'no' }
    expect(readSharedSearch(sharedSearchHash(restored))).toEqual(restored)
  })

  it('retains an existing percentage cohort without interpreting it as a criterion count', () => {
    const selection = requirementResponseSearch({ level: 'silver', criteria_count: 55, mode: 'percentage', value: 95 }, 'access_continuity')
    expect(selection.filters.metal).toEqual([195, 199])
  })

  it.each([
    ['baseline-1', 24, 1, [96, 96]], ['baseline-1', 24, 3, [88, 96]], ['baseline-1', 24, 5, [79, 96]],
    ['baseline-2', 19, 1, [195, 195]], ['baseline-2', 19, 3, [184, 195]], ['baseline-2', 19, 5, [174, 195]],
    ['baseline-3', 21, 1, [295, 295]], ['baseline-3', 21, 3, [286, 295]], ['baseline-3', 21, 5, [276, 295]],
  ] as const)('shares %s with %s criteria and up to %s remaining through editable Baseline filters', (level, criteria_count, value, baseline) => {
    const selection = requirementResponseSearch({ level, criteria_count, mode: 'remaining', value }, 'osps_qa_07_01')
    const restored = readSharedSearch(sharedSearchHash(selection))!
    expect(restored).toEqual(selection)
    expect(restored.filters).toMatchObject({ criteria: [{ id: 'OSPS-QA-07.01' }], baselineLevel: [level],
      baseline, metalLevel: 'none', metal: null, includeEmpty: true, responseGroup: null })
    expect(sharedSearchHash(selection)).not.toMatch(/response_group|group_|generation/)
    restored.filters.statuses = ['Unmet']
    restored.filters.advanced = { justification_present: 'yes' }
    expect(readSharedSearch(sharedSearchHash(restored))).toEqual(restored)
  })

  it.each([
    ['osps_qa_07_01', 'OSPS-QA-07.01'],
    ['osps_br_06_01', 'OSPS-BR-06.01'],
    ['osps_ac_03_01', 'OSPS-AC-03.01'],
    ['OSPS-QA-07.01', 'OSPS-QA-07.01'],
  ])('uses the public criterion ID for %s in links and API queries', (criterion, publicId) => {
    const selection = requirementResponseSearch({ level: 'baseline-3', criteria_count: 21, mode: 'remaining', value: 1 }, criterion)
    const hash = sharedSearchHash(selection)
    expect(new URLSearchParams(hash.split('?')[1]).get('criterion')).toBe(publicId)
    expect(searchParams(selection).get('criterion')).toBe(publicId)
  })

  it('retains a Baseline percentage cohort on its tiered scale', () => {
    const selection = requirementResponseSearch({ level: 'baseline-3', criteria_count: 21, mode: 'percentage', value: 90 }, 'osps_qa_07_01')
    expect(selection.filters.baseline).toEqual([290, 299])
    expect(selection.filters.metal).toBeNull()
  })

  it.each([
    ['passing', [100, 199]], ['silver', [200, 299]], ['gold', [300, 300]],
  ] as const)('uses the same language and %s badge filters for ordinary and new-tab navigation', (level, metal) => {
    const language = { language: { id: 'c++', label: 'C++' }, level }
    const opened = languageResponseSearch(language)
    const restored = readSharedSearch(languageResponseSearchHash(language))!
    expect(restored.filters).toMatchObject({ languages: [{ id: 'c++' }], metal, responseGroup: null, includeEmpty: true })
    expect(searchParams(restored).toString()).toBe(searchParams(opened).toString())
  })
})
