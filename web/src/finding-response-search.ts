import { languageResponseRange, type LanguageResponseSelection } from './language-response-selection'
import type { FindingLevel, FindingsResult } from './findings-types'
import { normalizeAdvanced } from './advanced-filters'
import { defaults } from './search'
import { sharedSearchHash } from './search-sharing'
import type { Range, Selection } from './types'

export function missingUrlResponseSearch(level: FindingLevel, criterion: string): Selection {
  const ranges: Record<FindingLevel, Range> = { passing: [0, 99], silver: [100, 199], gold: [200, 299] }
  return { query: '', filters: { ...defaults(), statuses: ['Met'], criteria: [{ id: criterion }], baselineLevel: 'none',
    metalLevel: [level], metal: ranges[level],
    advanced: normalizeAdvanced({ met_url_required: 'yes', justification_present: 'yes', justification_length: 'yes', justification_url: 'no' }) } }
}

export function requirementResponseSearch(cohort: Pick<FindingsResult['cohort'], 'criteria_count' | 'level' | 'mode' | 'value'>, criterion: string): Selection {
  const advanced = { received_points: 'no' } as const
  const count = cohort.criteria_count
  const offset = { passing: 0, silver: 100, gold: 200, 'baseline-1': 0, 'baseline-2': 100, 'baseline-3': 200 }[cohort.level]
  // Match analyze_hurdles.percentage: positive half-up rounding, capped below completion.
  const score = (remaining: number) => Math.min(Math.floor((200 * Math.max(0, count - remaining) + count) / (2 * count)), 99)
  const minimum = cohort.mode === 'remaining' ? score(cohort.value) : cohort.value
  const maximum = cohort.mode === 'remaining' ? score(1) : 99
  if (cohort.level === 'baseline-1' || cohort.level === 'baseline-2' || cohort.level === 'baseline-3') {
    const id = criterion.replace(/^osps_([a-z]+)_(\d+)_(\d+)$/, (_, category: string, control: string, requirement: string) => `OSPS-${category.toUpperCase()}-${control}.${requirement}`)
    return { query: '', filters: { ...defaults(), criteria: [{ id }], metalLevel: 'none',
      advanced, baselineLevel: [cohort.level], baseline: [offset + minimum, offset + maximum] } }
  }
  return { query: '', filters: { ...defaults(), criteria: [{ id: criterion }], metalLevel: [cohort.level],
    advanced, baselineLevel: 'none', metal: [offset + minimum, offset + maximum] } }
}

export function languageResponseSearch(value: LanguageResponseSelection): Selection {
  return { query: '', filters: { ...defaults(), languages: [{ ...value.language }], metal: languageResponseRange(value.level) } }
}

export function languageResponseSearchHash(value: LanguageResponseSelection): string {
  return sharedSearchHash(languageResponseSearch(value))
}
