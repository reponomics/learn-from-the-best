import type { AdvancedFilters, Filters, TriState } from './types'

export const advancedKeys = ['na_allowed', 'na_justification_required', 'met_justification_required', 'met_url_required',
  'justification_present', 'justification_length', 'justification_url', 'received_points'] as const

// Each stronger requirement entails its broader requirement.
export const requirementPairs = [
  ['na_allowed', 'na_justification_required'],
  ['met_justification_required', 'met_url_required'],
] as const

export function conflictingRequirements(value: AdvancedFilters): boolean {
  return requirementPairs.some(([broader, stronger]) => value[broader] === 'no' && value[stronger] === 'yes')
}

function inferRequirements(value: AdvancedFilters) {
  for (const [broader, stronger] of requirementPairs) {
    if (value[stronger] === 'yes' && value[broader] !== 'no') value[broader] = 'yes'
    if (value[broader] === 'no' && value[stronger] !== 'yes') value[stronger] = 'no'
  }
}

function updateCompanionRequirement(next: AdvancedFilters, companion: keyof AdvancedFilters, value: TriState, forcingValue: 'yes' | 'no') {
  const conflictingValue = forcingValue === 'yes' ? 'no' : 'yes'
  if (value === forcingValue) next[companion] = forcingValue
  else if (value === 'any' && next[companion] === conflictingValue) delete next[companion]
}

export function changeAdvanced(current: AdvancedFilters, key: keyof AdvancedFilters, value: TriState): AdvancedFilters {
  const next = { ...current, [key]: value }
  for (const [broader, stronger] of requirementPairs) {
    if (key === broader) updateCompanionRequirement(next, stronger, value, 'no')
    if (key === stronger) updateCompanionRequirement(next, broader, value, 'yes')
  }
  return normalizeAdvanced(next)
}

export function normalizeAdvanced(value: AdvancedFilters = {}): AdvancedFilters {
  const result: AdvancedFilters = {}
  for (const key of advancedKeys) if (value[key] === 'yes' || value[key] === 'no') result[key] = value[key]
  if (result.justification_present !== 'yes') {
    delete result.justification_length
    delete result.justification_url
  } else if (result.justification_length !== 'yes') delete result.justification_url
  inferRequirements(result)
  return result
}

export function hasAdvanced(filters: Filters): boolean {
  return Object.keys(normalizeAdvanced(filters.advanced)).length > 0
}

export function advancedParams(params: URLSearchParams, filters: Filters) {
  const values = normalizeAdvanced(filters.advanced)
  for (const key of advancedKeys) if (values[key]) params.set(key, values[key] === 'yes' ? '1' : '0')
}
