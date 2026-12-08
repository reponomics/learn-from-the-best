import type { AdvancedFilters, Filters } from './types'

export const advancedKeys = ['na_allowed', 'na_justification_required', 'met_justification_required', 'met_url_required',
  'justification_present', 'justification_length', 'justification_url'] as const

export function normalizeAdvanced(value: AdvancedFilters = {}): AdvancedFilters {
  const result: AdvancedFilters = {}
  for (const key of advancedKeys) if (value[key] === 'yes' || value[key] === 'no') result[key] = value[key]
  if (result.justification_present !== 'yes') {
    delete result.justification_length
    delete result.justification_url
  } else if (result.justification_length !== 'yes') delete result.justification_url
  return result
}

export function hasAdvanced(filters: Filters): boolean {
  return Object.keys(normalizeAdvanced(filters.advanced)).length > 0
}

export function advancedParams(params: URLSearchParams, filters: Filters) {
  const values = normalizeAdvanced(filters.advanced)
  for (const key of advancedKeys) if (values[key]) params.set(key, values[key] === 'yes' ? '1' : '0')
}
