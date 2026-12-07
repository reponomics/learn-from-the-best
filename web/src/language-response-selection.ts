import type { FindingLevel } from './findings-types'
import type { Filters, Language, Range } from './types'

export interface LanguageResponseSelection {
  language: Pick<Language, 'id' | 'label'>;
  level: FindingLevel;
}

const badgeRanges: Record<FindingLevel, Range> = { passing: [100, 199], silver: [200, 299], gold: [300, 300] }
const parameterKeys = ['language', 'language_label', 'badge']

export function languageResponseRange(level: FindingLevel): Range {
  return [...badgeRanges[level]]
}

export function languageResponseHash(selection: LanguageResponseSelection): string {
  return `#responses?${new URLSearchParams({ language: selection.language.id, language_label: selection.language.label, badge: selection.level })}`
}

function validLabel(value: string | null): value is string {
  return value !== null && value.trim().length > 0 && value.length <= 200 && !value.includes('\0')
}

export function languageResponseFromHash(hash: string): LanguageResponseSelection | null {
  if (!hash.startsWith('#responses?')) return null
  const params = new URLSearchParams(hash.slice('#responses?'.length))
  if (parameterKeys.some(key => params.getAll(key).length !== 1)
    || [...params.keys()].some(key => !parameterKeys.includes(key))) return null
  const id = params.get('language'), label = params.get('language_label'), level = params.get('badge')
  if (!validLabel(id) || !validLabel(label) || !Object.hasOwn(badgeRanges, level ?? '')) return null
  return { language: { id, label }, level: level as FindingLevel }
}

export function languageResponseFromFilters(filters: Filters): LanguageResponseSelection | null {
  if (filters.languages.length !== 1 || !filters.metal) return null
  const level = (Object.keys(badgeRanges) as FindingLevel[]).find(key => badgeRanges[key].every((value, index) => value === filters.metal![index]))
  const language = filters.languages[0]
  return level ? { language: { id: language.id, label: language.label }, level } : null
}
