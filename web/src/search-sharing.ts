import { advancedKeys, conflictingRequirements, normalizeAdvanced } from './advanced-filters'
import { defaults, projectResults, searchParams, validate } from './search'
import { responseGroupFromHash } from './response-selection'
import { MAX_CONDITIONS, MAX_QUERY_LENGTH } from './search-limits'
import type { Condition, Filters, Range, RecordedStatus, Selection, SeriesSelection } from './types'

const prefix = '#responses?'
const maxFragment = 32_768
const repeated = new Set(['project', 'criterion', 'language', 'category', 'status'])
const groupKeys = ['response_group', 'group_level', 'group_remaining', 'group_criterion', 'group_generation']
const responseKeys = ['q', 'track', 'metal_level', 'baseline_level', 'criterion', 'category', 'status', 'include_empty', ...advancedKeys, ...groupKeys]
const allowed = new Set(['search', 'conditions', 'project', 'language', 'gteq', 'lteq', 'baseline_gteq', 'baseline_lteq',
  'baseline_answered', 'date_field', 'date_from', 'date_to', ...responseKeys])
const statuses: RecordedStatus[] = ['Met', 'Unmet', 'N/A', '?', 'No status']

function requireValue(ok: boolean, message: string): asserts ok {
  if (!ok) throw new Error(message)
}

function text(value: unknown, label: string, maximum: number, empty = false): string {
  requireValue(typeof value === 'string', `${label} must be text.`)
  requireValue(!value.includes('\0') && [...value].length <= maximum && (empty || Boolean(value.trim())), `Invalid ${label.toLowerCase()}.`)
  // URLSearchParams replaces unpaired surrogates; reject them before that can change a filter.
  try { encodeURIComponent(value) } catch { throw new Error(`${label} must contain valid Unicode.`) }
  return value
}

function choice<T extends string>(value: string, choices: readonly T[], label: string): T {
  requireValue(choices.includes(value as T), `Invalid ${label}.`)
  return value as T
}

function scope<T extends string>(value: string | null, choices: readonly T[]): SeriesSelection<T> {
  if (value === null || value === 'all' || value === 'none') return value ?? 'all'
  const values = value.split(',').map(item => choice(item, choices, 'criterion level'))
  requireValue(new Set(values).size === values.length, 'Criterion levels must not repeat.')
  return values
}

function range(params: URLSearchParams, name = ''): Range | null {
  const lower = params.get(`${name}gteq`), upper = params.get(`${name}lteq`)
  if (lower === null && upper === null) return null
  requireValue(lower !== null && upper !== null && /^\d+$/.test(lower) && /^\d+$/.test(upper), 'Provide both integer progress bounds.')
  const values: Range = [Number(lower), Number(upper)]
  requireValue(values[0] >= 0 && values[0] <= values[1] && values[1] <= 300, 'Progress must be between 0 and 300, with minimum no greater than maximum.')
  return values
}

function date(value: string | null): string {
  if (value === null) return ''
  const parsed = new Date(`${value}T00:00:00Z`)
  requireValue(/^\d{4}-\d{2}-\d{2}$/.test(value) && value.slice(0, 4) !== '0000' && Number.isFinite(parsed.valueOf()), 'Provide a valid YYYY-MM-DD date.')
  requireValue(parsed.toISOString().slice(0, 10) === value, 'Provide a valid calendar date.')
  return value
}

function projectId(value: string): number {
  const id = Number(value)
  requireValue(/^\d+$/.test(value) && Number.isSafeInteger(id) && id > 0, 'Invalid project ID.')
  return id
}

function commonFilters(params: URLSearchParams): Filters {
  const f = defaults()
  f.projects = params.getAll('project').map(value => ({ id: projectId(value), name: null }))
  f.languages = params.getAll('language').map(value => {
    const id = text(value, 'Language', 200)
    const label = id === '@unknown' ? 'Unknown language' : id === '@none' ? 'No implementation language' : id
    return { id, label }
  })
  f.metal = range(params); f.baseline = range(params, 'baseline_')
  f.baselineAnswered = params.has('baseline_answered') ? choice(params.get('baseline_answered')!, ['0', '1'], 'Baseline participation') : ''
  f.dateField = choice(params.get('date_field') ?? 'updated_at', ['created_at', 'updated_at'], 'date field')
  f.dateFrom = date(params.get('date_from')); f.dateTo = date(params.get('date_to'))
  requireValue(!params.has('date_field') || Boolean(f.dateFrom || f.dateTo), 'A date field needs at least one date bound.')
  return f
}

function conditions(raw: string): Condition[] {
  let parsed: unknown
  try { parsed = JSON.parse(raw) } catch { throw new Error('Invalid project conditions.') }
  requireValue(Array.isArray(parsed) && parsed.length <= MAX_CONDITIONS, `Use at most ${MAX_CONDITIONS} project conditions.`)
  return parsed.map((item: unknown) => {
    requireValue(typeof item === 'object' && item !== null && !Array.isArray(item), 'Invalid project condition.')
    requireValue(Object.keys(item).every(key => ['criterion', 'status', 'text'].includes(key)), 'Unsupported project condition field.')
    requireValue('criterion' in item, 'Each condition needs a criterion.')
    const result: Condition = { criterion: text(item.criterion, 'Criterion', 100) }
    if ('status' in item) result.status = choice(text(item.status, 'Status', 20), statuses, 'answer status')
    if ('text' in item) result.text = text(item.text, 'Condition text', MAX_QUERY_LENGTH, true)
    return result
  })
}

function responseFilters(params: URLSearchParams, f: Filters): string {
  const query = text(params.get('q') ?? '', 'Search text', MAX_QUERY_LENGTH, true)
  requireValue(!params.has('track') || params.get('track') === 'all', 'Unsupported assessment track.')
  requireValue(!params.has('track') || !params.has('metal_level') && !params.has('baseline_level'), 'Do not mix track and criterion level filters.')
  f.metalLevel = scope(params.get('metal_level'), ['passing', 'silver', 'gold'])
  f.baselineLevel = scope(params.get('baseline_level'), ['baseline-1', 'baseline-2', 'baseline-3'])
  f.criteria = params.getAll('criterion').map(value => ({ id: text(value, 'Criterion', 100) }))
  f.categories = params.getAll('category').map(value => text(value, 'Category', 200))
  f.statuses = params.getAll('status').map(value => choice(value, statuses, 'answer status'))
  f.includeEmpty = choice(params.get('include_empty') ?? '0', ['0', '1'], 'justification setting') === '1'
  const advanced: NonNullable<Filters['advanced']> = {}
  for (const key of advancedKeys) {
    if (params.has(key)) advanced[key] = choice(params.get(key)!, ['0', '1'], key) === '1' ? 'yes' : 'no'
  }
  // Earlier shared searches used include_empty=0 for the justification-only view.
  if (!f.includeEmpty && !params.has('justification_present')) advanced.justification_present = 'yes'
  requireValue(!conflictingRequirements(advanced), 'Criterion requirements conflict.')
  const normalized = normalizeAdvanced(advanced)
  requireValue(Object.keys(advanced).every(key => advanced[key as keyof typeof advanced] === normalized[key as keyof typeof advanced]), 'Justification filters require their parent selections.')
  requireValue(advanced.justification_present !== 'no' || !query, 'Search text conflicts with no justification.')
  if (Object.keys(normalized).length) f.advanced = normalized
  f.includeEmpty = true
  if (groupKeys.some(key => params.has(key))) {
    f.responseGroup = responseGroupFromHash(`${prefix}${params}`)
    requireValue(f.responseGroup !== null, 'Invalid or incomplete response group.')
  }
  return query
}

function checkRequestSize(selection: Selection) {
  const params = searchParams(selection)
  // Leave room for any signed-64-bit pagination cursor accepted by the server.
  params.set('after', '9223372036854775807')
  const limit = projectResults(selection.filters) ? 24_576 : 4096
  requireValue(params.toString().length <= limit, 'This search is too large to share. Remove some filters or shorten the text.')
}

function checkedParameters(raw: string): URLSearchParams {
  try { decodeURIComponent(raw.replace(/\+/g, ' ')) } catch { throw new Error('The shared search contains invalid URL encoding.') }
  const params = new URLSearchParams(raw)
  for (const [key, value] of params) {
    requireValue(allowed.has(key), `Unsupported search parameter: ${key.slice(0, 80)}.`)
    requireValue(repeated.has(key) || params.getAll(key).length === 1, `Search parameter ${key} must appear once.`)
    requireValue(!value.includes('\0'), 'Search filters cannot contain null characters.')
  }
  requireValue(params.get('search') === '1', 'Unsupported shared search.')
  return params
}

export function readSharedSearch(hash: string): Selection | null {
  if (!hash.startsWith(prefix)) return null
  requireValue(hash.length <= maxFragment, 'The shared search link is too long.')
  const raw = hash.slice(prefix.length)
  if (!new URLSearchParams(raw).has('search')) return null
  const params = checkedParameters(raw), filters = commonFilters(params)
  let query = ''
  if (params.has('conditions')) {
    requireValue(!responseKeys.some(key => params.has(key)), 'Do not mix project conditions and response filters.')
    filters.conditions = conditions(params.get('conditions')!)
    filters.projectsOnly = true
  } else query = responseFilters(params, filters)
  const selection = { query, filters }
  const problem = validate(selection)
  requireValue(!problem, problem)
  checkRequestSize(selection)
  return selection
}

export function sharedSearchHash(selection: Selection): string {
  const problem = validate(selection)
  requireValue(!problem, problem)
  // Reject malformed strings before URLSearchParams can replace their characters.
  text(selection.query, 'Search text', MAX_QUERY_LENGTH, true)
  for (const item of selection.filters.criteria) text(item.id, 'Criterion', 100)
  for (const item of selection.filters.languages) text(item.id, 'Language', 200)
  for (const item of selection.filters.categories) text(item, 'Category', 200)
  for (const item of selection.filters.conditions) {
    text(item.criterion, 'Criterion', 100)
    if (item.text !== undefined) text(item.text, 'Condition text', MAX_QUERY_LENGTH, true)
  }
  requireValue(selection.filters.advanced?.justification_present !== 'no' || !selection.query, 'Search text conflicts with no justification.')
  const params = searchParams(selection)
  params.delete('after')
  const hash = `${prefix}search=1&${params}`
  readSharedSearch(hash)
  return hash
}
