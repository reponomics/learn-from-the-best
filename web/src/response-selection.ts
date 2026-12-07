import type { FindingLevel } from './findings-types'

export interface ResponseGroup {
  study: 'requirements';
  level: FindingLevel;
  remaining: 1 | 3 | 5;
  criterion: string;
  generation: string;
}

const badgeNames = { passing: 'Passing', silver: 'Silver', gold: 'Gold' }
const groupKeys = ['response_group', 'group_level', 'group_remaining', 'group_criterion', 'group_generation']

export function responseGroupLabel(group: ResponseGroup): string {
  const count = group.remaining === 1 ? '1 left' : `1–${group.remaining} left`
  return `${badgeNames[group.level]} · ${count} · ${group.criterion}`
}

export function responseGroupParams(group: ResponseGroup): URLSearchParams {
  return new URLSearchParams({ response_group: group.study, group_level: group.level, group_remaining: String(group.remaining),
    group_criterion: group.criterion, group_generation: group.generation })
}

export function responseGroupHash(group: ResponseGroup): string {
  return `#responses?${responseGroupParams(group)}`
}

export function responseGroupFromHash(hash: string): ResponseGroup | null {
  if (!hash.startsWith('#responses?')) return null
  const params = new URLSearchParams(hash.slice('#responses?'.length))
  if (!params.has('response_group')) return null
  if (groupKeys.some(key => params.getAll(key).length !== 1)) return null
  const level = params.get('group_level'), remaining = Number(params.get('group_remaining'))
  const criterion = params.get('group_criterion')!, generation = params.get('group_generation')!
  if (params.get('response_group') !== 'requirements' || !['passing', 'silver', 'gold'].includes(level ?? '')
    || ![1, 3, 5].includes(remaining) || !/^[A-Za-z0-9_:-]{1,100}$/.test(criterion) || !/^[a-f0-9]{64}$/.test(generation)) return null
  return { study: 'requirements', level: level as FindingLevel, remaining: remaining as 1 | 3 | 5, criterion, generation }
}
