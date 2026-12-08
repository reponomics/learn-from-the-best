import { advancedParams, conflictingRequirements, hasAdvanced } from './advanced-filters'
import { responseGroupLabel, responseGroupParams } from './response-selection'
import { MAX_CONDITIONS, MAX_QUERY_LENGTH, MIN_QUERY_LENGTH } from './search-limits'
import type { Filters, Selection, Range, Condition } from './types'

export function defaults(): Filters {
  return { projects: [], criteria: [], categories: [], languages: [], statuses: [], responseGroup: null, metalLevel: 'all', baselineLevel: 'all', metal: null, baseline: null,
    baselineAnswered: '', dateField: 'updated_at', dateFrom: '', dateTo: '', includeEmpty: true, conditions: [], projectsOnly: false }
}

export function projectResults(filters: Filters): boolean {
  return filters.projectsOnly || filters.conditions.length > 0
}

export function hasProjectFilters(f: Filters): boolean {
  return Boolean(f.projects.length || f.languages.length || f.metal || f.baseline || f.baselineAnswered !== '' || f.dateFrom || f.dateTo)
}

export function hasResponseScope(f: Filters): boolean {
  return f.metalLevel !== 'all' || f.baselineLevel !== 'all'
}

function hasResponseFilters(f: Filters): boolean {
  return Boolean(f.criteria.length || f.categories.length || f.statuses.length || f.responseGroup || hasResponseScope(f) || hasAdvanced(f))
}

export function hasFilters(f: Filters): boolean {
  return hasProjectFilters(f) || hasResponseFilters(f)
}

export function validate(selection: Selection): string {
  return validateSharedFilters(selection.filters)
    || (projectResults(selection.filters) ? validateProjects(selection) : validateResponses(selection))
}

function validateSharedFilters(f: Filters): string {
  if (conflictingRequirements(f.advanced || {})) return 'Criterion requirements conflict. Choose compatible requirements.'
  if (f.dateFrom && f.dateTo && f.dateFrom > f.dateTo) return 'The start date must be on or before the end date.'
  if ([f.metal, f.baseline].some(r => r && !validRange(r))) return 'Progress must be between 0 and 300, with minimum no greater than maximum.'
  return ''
}

function validateResponses({ query }: Selection): string {
  const length = [...query].length
  if (length > MAX_QUERY_LENGTH) return `Use at most ${MAX_QUERY_LENGTH} characters.`
  if (length > 0 && length < MIN_QUERY_LENGTH) return `Type at least ${MIN_QUERY_LENGTH} characters, or clear the text to browse responses.`
  return ''
}

function validateProjects({ query, filters: f }: Selection): string {
  if (query || hasResponseFilters(f)) return 'Clear the response text and response scope before matching projects.'
  if (f.conditions.length > MAX_CONDITIONS) return `Use at most ${MAX_CONDITIONS} conditions.`
  if (!f.conditions.length && !hasProjectFilters(f)) return 'Choose a project filter or add a criterion condition.'
  return f.conditions.map(validateCondition).find(Boolean) || ''
}

function validateCondition(condition: Condition): string {
  if (!condition.criterion || (!condition.status && !condition.text)) return 'Each condition needs a criterion and a status or response text.'
  const length = [...(condition.text || '')].length
  if (length && (length < MIN_QUERY_LENGTH || length > MAX_QUERY_LENGTH)) return `Condition text must contain between ${MIN_QUERY_LENGTH} and ${MAX_QUERY_LENGTH} characters.`
  return ''
}

export function validRange(r: Range): boolean {
  return r.every(n => Number.isInteger(n) && n >= 0 && n <= 300) && r[0] <= r[1]
}

function rangeParams(params: URLSearchParams, range: Range | null, prefix = '') {
  if (!range) return
  params.set(`${prefix}gteq`, String(range[0]))
  params.set(`${prefix}lteq`, String(range[1]))
}

export function searchParams(selection: Selection, after = 0): URLSearchParams {
  const params = new URLSearchParams({ after: String(after) })
  if (projectResults(selection.filters)) params.set('conditions', JSON.stringify(selection.filters.conditions))
  else addResponseParams(params, selection)
  addProjectParams(params, selection.filters)
  return params
}

function addResponseParams(params: URLSearchParams, { query, filters: f }: Selection) {
  params.set('q', query)
  advancedParams(params, f)
  if (hasResponseScope(f)) {
    params.set('metal_level', Array.isArray(f.metalLevel) ? f.metalLevel.join(',') : f.metalLevel)
    params.set('baseline_level', Array.isArray(f.baselineLevel) ? f.baselineLevel.join(',') : f.baselineLevel)
  } else params.set('track', 'all')
  for (const criterion of f.criteria) params.append('criterion', criterion.id)
  for (const category of f.categories) params.append('category', category)
  for (const status of f.statuses) params.append('status', status)
  if (f.responseGroup) responseGroupParams(f.responseGroup).forEach((value, key) => params.set(key, value))
  if (f.includeEmpty) params.set('include_empty', '1')
}

function addProjectParams(params: URLSearchParams, f: Filters) {
  for (const project of f.projects) params.append('project', String(project.id))
  for (const language of f.languages) params.append('language', language.id)
  rangeParams(params, f.metal)
  rangeParams(params, f.baseline, 'baseline_')
  if (f.baselineAnswered !== '') params.set('baseline_answered', f.baselineAnswered)
  addDateParams(params, f)
}

function addDateParams(params: URLSearchParams, f: Filters) {
  if (!f.dateFrom && !f.dateTo) return
  params.set('date_field', f.dateField)
  if (f.dateFrom) params.set('date_from', f.dateFrom)
  if (f.dateTo) params.set('date_to', f.dateTo)
}

export const levels = {
  all: [],
  metal: [{ label: 'All levels', value: '' }, { label: 'Passing', value: 'passing' }, { label: 'Silver', value: 'silver' }, { label: 'Gold', value: 'gold' }],
  baseline: [{ label: 'All levels', value: '' }, { label: 'Level 1', value: 'baseline-1' }, { label: 'Level 2', value: 'baseline-2' }, { label: 'Level 3', value: 'baseline-3' }],
}

export function rangeLabel(r: Range): string {
  return r[0] === r[1] ? `${r[0]}%` : `${r[0]}–${r[1]}%`
}

export function categoryLabel(category: string): string {
  if (category.startsWith('metal:')) return `Metal: ${category.slice(6)}`
  if (category.startsWith('baseline:')) return `Baseline: ${category.slice(9)}`
  return category
}

export interface FilterChip { key: keyof Filters; label: string }

export function chips(f: Filters): FilterChip[] {
  return [...identityChips(f), ...scopeChips(f), ...answerChips(f), ...progressChips(f), ...dateChips(f), ...displayChips(f)]
}

function identityChips(f: Filters): FilterChip[] {
  const items: FilterChip[] = []
  for (const project of f.projects) items.push({ key: 'projects', label: project.name || `Project ${project.id}` })
  for (const criterion of f.criteria) items.push({ key: 'criteria', label: criterion.id })
  for (const category of f.categories) items.push({ key: 'categories', label: categoryLabel(category) })
  for (const language of f.languages) items.push({ key: 'languages', label: language.label })
  return items
}

function scopeChips(f: Filters): FilterChip[] {
  const items: FilterChip[] = []
  if (f.metalLevel !== 'all') items.push({ key: 'metalLevel', label: f.metalLevel === 'none' ? 'Exclude Metal' : `Metal: ${Array.isArray(f.metalLevel) ? f.metalLevel.join(', ') : f.metalLevel}` })
  if (f.baselineLevel !== 'all') items.push({ key: 'baselineLevel', label: f.baselineLevel === 'none' ? 'Exclude Baseline' : `Baseline: ${Array.isArray(f.baselineLevel) ? f.baselineLevel.map(level => level.replace('baseline-', 'Level ')).join(', ') : f.baselineLevel}` })
  return items
}

function answerChips(f: Filters): FilterChip[] {
  const items: FilterChip[] = []
  if (f.statuses.length) items.push({ key: 'statuses', label: `Answer: ${f.statuses.join(', ')}` })
  if (f.responseGroup) items.push({ key: 'responseGroup', label: responseGroupLabel(f.responseGroup) })
  return items
}

function progressChips(f: Filters): FilterChip[] {
  const items: FilterChip[] = []
  if (f.metal) items.push({ key: 'metal', label: f.metal[0] === 300 ? 'Gold' : `Metal ${rangeLabel(f.metal)}` })
  if (f.baseline) items.push({ key: 'baseline', label: `Baseline ${rangeLabel(f.baseline)}` })
  if (f.baselineAnswered !== '') items.push({ key: 'baselineAnswered', label: f.baselineAnswered === '0' ? 'No Baseline answers' : 'Has Baseline answers' })
  return items
}

function dateChips(f: Filters): FilterChip[] {
  if (!f.dateFrom && !f.dateTo) return []
  const field = f.dateField === 'updated_at' ? 'Updated' : 'Created'
  return [{ key: 'dateFrom', label: `${field} ${f.dateFrom || 'any time'} → ${f.dateTo || 'now'}` }]
}

function displayChips(f: Filters): FilterChip[] {
  const items: FilterChip[] = []
  if (f.projectsOnly && !f.conditions.length) items.push({ key: 'projectsOnly', label: 'Projects' })
  return items
}

export function removeFilter(f: Filters, key: keyof Filters): Filters {
  const next = { ...f, [key]: defaults()[key] }
  if (key === 'dateFrom') next.dateTo = ''
  return next
}
