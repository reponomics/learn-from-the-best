import { describe, expect, it } from 'vitest'
import { responseGroupFromHash, responseGroupHash, responseGroupLabel, responseGroupParams, type ResponseGroup } from './response-selection'

const group: ResponseGroup = { study: 'requirements', level: 'silver', remaining: 3, criterion: 'access_continuity', generation: 'a'.repeat(64) }

describe('response group links', () => {
  it('round-trips exact group identity and labels its scope', () => {
    expect(responseGroupFromHash(responseGroupHash(group))).toEqual(group)
    expect(Object.fromEntries(responseGroupParams(group))).toEqual({ response_group: 'requirements', group_level: 'silver',
      group_remaining: '3', group_criterion: 'access_continuity', group_generation: 'a'.repeat(64) })
    expect(responseGroupLabel(group)).toBe('Silver · 1–3 left · access_continuity')
    expect(responseGroupLabel({ ...group, level: 'gold', remaining: 1 })).toBe('Gold · 1 left · access_continuity')
  })

  it('does not treat an unrelated or malformed hash as a valid finding selection', () => {
    for (const hash of ['#findings/requirements', '#responses', '#responses?q=review', '#responses?response_group=requirements']) {
      expect(responseGroupFromHash(hash)).toBeNull()
    }
    for (const [key, value] of [['response_group', 'unknown'], ['group_level', 'baseline-1'], ['group_remaining', '2'],
      ['group_criterion', ''], ['group_criterion', '<unsafe>'], ['group_generation', 'old']]) {
      const params = responseGroupParams(group); params.set(key!, value!)
      expect(responseGroupFromHash(`#responses?${params}`)).toBeNull()
    }
    expect(responseGroupFromHash(`${responseGroupHash(group)}&group_level=gold`)).toBeNull()
  })
})
