<script setup lang="ts">
import { computed, nextTick, ref, watch } from 'vue'
import ProgressFilter from './ProgressFilter.vue'
import LookupField from './LookupField.vue'
import CategoryFilter from './CategoryFilter.vue'
import { filterGroups } from '../filter-groups'
import { categoryLabel, rangeLabel } from '../search'
import type { Filters, Suggestion, SeriesSelection } from '../types'
const props = defineProps<{ filters: Filters }>()
const emit = defineEmits<{ 'update:filters': [Filters]; 'clear-filters': [] }>()
const groups = filterGroups.map(group => group.label)
const groupIds = filterGroups.map(group => group.id)
const active = ref(0)
const root = ref<HTMLElement>()
watch(() => [props.filters.criteria.length, props.filters.languages.length, props.filters.projects.length], async (lengths, previous) => {
  if (!lengths.some((length, index) => length > previous[index])) return
  await nextTick()
  root.value?.querySelector<HTMLElement>('.selection-row > .picked:last-of-type')?.scrollIntoView?.({ block: 'nearest', inline: 'end' })
})
const tablist = ref<HTMLElement>()
const terms = ref({ criterion: '', language: '', project: '' })
const commonLanguages = ['C', 'C++', 'Go', 'Java', 'JavaScript', 'Python', 'Rust', 'TypeScript']
const series = [
  { key: 'metalLevel', id: 'metal', label: 'Metal', levels: [
    { label: 'Passing', value: 'passing' }, { label: 'Silver', value: 'silver' }, { label: 'Gold', value: 'gold' },
  ] },
  { key: 'baselineLevel', id: 'baseline', label: 'Baseline', levels: [
    { label: 'Level 1', value: 'baseline-1' }, { label: 'Level 2', value: 'baseline-2' }, { label: 'Level 3', value: 'baseline-3' },
  ] },
] as const
function selected(value: SeriesSelection, level: string): boolean {
  return value === 'all' || (Array.isArray(value) && value.some(item => item === level))
}
function toggleLevel(item: typeof series[number], level: string, checked: boolean) {
  const values = item.levels.filter(option => option.value === level ? checked : selected(props.filters[item.key], option.value)).map(option => option.value)
  patch({ [item.key]: values.length === item.levels.length ? 'all' : values.length ? values : 'none' })
}
const matching = computed(() => props.filters.conditions.length > 0 || props.filters.projectsOnly)
function seriesValue(f: Filters): string {
  return series.filter(item => f[item.key] !== 'all').map(item => {
    const value = f[item.key]
    return value === 'none' ? `excluding ${item.label}` : `${item.label}, ${item.levels.filter(level => selected(value, level.value)).map(level => level.label).join(', ')}`
  }).join('; ')
}
function scoreValue(f: Filters): string {
  const values: string[] = []
  if (f.metal) values.push(`metal ${rangeLabel(f.metal)}`)
  if (f.baseline) values.push(`Baseline ${rangeLabel(f.baseline)}`)
  if (f.baselineAnswered !== '') values.push(f.baselineAnswered === '1' ? 'has Baseline answers' : 'no Baseline answers')
  return values.join(', ')
}
function dateValue(f: Filters): string {
  if (!f.dateFrom && !f.dateTo) return ''
  const field = f.dateField === 'updated_at' ? 'Updated' : 'Created'
  return `${field}, ${f.dateFrom || 'any date'} to ${f.dateTo || 'any date'}`
}
const groupValues = computed(() => {
  const f = props.filters
  return [seriesValue(f), scoreValue(f), [...f.categories.map(categoryLabel), ...f.criteria.map(item => item.id)].join(', '), f.languages.map(item => item.label).join(', '), f.projects.map(item => item.name || `Project ${item.id}`).join(', '), dateValue(f)]
})
function patch(value: Partial<Filters>) { emit('update:filters', { ...props.filters, ...value }) }
function clearGroup(index: number) {
  const values: Partial<Filters>[] = [{ metalLevel: 'all', baselineLevel: 'all' }, { metal: null, baseline: null, baselineAnswered: '' }, { criteria: [], categories: [] }, { languages: [] }, { projects: [] }, { dateField: 'updated_at', dateFrom: '', dateTo: '' }]
  patch(values[index])
}
async function move(event: KeyboardEvent) {
  const moves: Record<string, number> = { ArrowRight: (active.value + 1) % groups.length, ArrowLeft: (active.value + groups.length - 1) % groups.length, Home: 0, End: groups.length - 1 }
  const next = moves[event.key]
  if (next === undefined) return
  event.preventDefault(); active.value = next
  await nextTick()
  tablist.value?.querySelectorAll<HTMLButtonElement>('[role=tab]')[next]?.focus()
}
function choose(option: Suggestion) {
  if (option.criterion) {
    const criterion = option.criterion
    patch({ criteria: [...props.filters.criteria.filter(item => item.id !== criterion.id), criterion], metalLevel: 'all', baselineLevel: 'all' })
    terms.value.criterion = ''
  }
  if (option.project) {
    const project = option.project
    patch({ projects: [...props.filters.projects.filter(item => item.id !== project.id), project] })
    terms.value.project = ''
  }
  if (option.language) {
    const language = option.language
    patch({ languages: [...props.filters.languages.filter(item => item.id !== language.id), language] })
    terms.value.language = ''
  }
}
function language(label: string) {
  const id = label.toLowerCase()
  patch({ languages: props.filters.languages.some(item => item.id === id)
    ? props.filters.languages.filter(item => item.id !== id)
    : [...props.filters.languages, { id, label }] })
}
</script>
<template>
  <div ref="root" class="inline-filters" data-testid="filters">
    <div class="filter-heading">
      <span class="groups-label">Narrow by</span>
      <div ref="tablist" class="filter-tabs" role="tablist" data-testid="filter-tabs" aria-label="Narrow by" @keydown="move">
        <button v-for="(group, index) in groups" :id="`filter-tab-${index}`" :key="group" :data-testid="`filter-${groupIds[index]}-tab`" type="button" role="tab" :aria-selected="active === index" :tabindex="active === index ? 0 : -1" :aria-controls="`filter-panel-${index}`" :aria-label="groupValues[index] ? `${group}, set: ${groupValues[index]}` : group" :data-set="Boolean(groupValues[index])" @click="active = index">{{ group }}<span v-if="groupValues[index]" class="set-dot" aria-hidden="true">●</span></button>
      </div>
      <div class="filter-actions">
        <span class="group-action"><button v-if="groupValues[active]" type="button" :data-testid="`filter-${groupIds[active]}-clear`" class="text-button" :aria-label="`Clear ${groups[active]?.toLowerCase()}`" @click="clearGroup(active)">Clear</button></span>
        <span class="all-action"><button v-if="groupValues.some(Boolean) || filters.conditions.length" type="button" data-testid="filters-clear-all" class="text-button" @click="emit('clear-filters')">Clear all</button></span>
      </div>
    </div>
    <section v-for="(group, index) in groups" v-show="active === index" :id="`filter-panel-${index}`" :key="group" role="tabpanel" :aria-labelledby="`filter-tab-${index}`" tabindex="0" class="filter-panel">
      <template v-if="active === index">
      <template v-if="index === 0">
        <div v-if="matching" class="scope-note">Badge series and criterion filters apply to responses. Clear the project query to filter responses.</div>
        <div v-else class="series-fields">
          <div v-for="item in series" :key="item.id" class="series-row">
            <button type="button" class="series-choice" :data-testid="`filter-series-${item.id}`" :aria-label="`${filters[item.key] === 'all' ? 'Uncheck' : 'Check'} all ${item.label} levels`" @click="patch({ [item.key]: filters[item.key] === 'all' ? 'none' : 'all' })">{{ item.label }}</button>
            <div class="radio-row" role="group" :aria-label="`${item.label} criteria level`">
              <label v-for="level in item.levels" :key="level.value"><input type="checkbox" :data-testid="`filter-${item.id}-level-${level.value}`" :checked="selected(filters[item.key], level.value)" @change="toggleLevel(item, level.value, ($event.target as HTMLInputElement).checked)"><span>{{ level.label }}</span></label>
            </div>
          </div>
        </div>
      </template>
      <div v-else-if="index === 1" class="score-rows">
        <ProgressFilter data-testid="filter-metal-progress" :model-value="filters.metal" label="Metal" gold @update:model-value="patch({ metal: $event })" />
        <ProgressFilter data-testid="filter-baseline-progress" :model-value="filters.baseline" label="Baseline" @update:model-value="patch({ baseline: $event })" />
      </div>
      <div v-else-if="index === 2" class="lookup-panel">
        <p v-if="matching" class="control-note">Criterion filters apply to responses. Clear the project query to choose a criterion.</p>
        <template v-else>
          <div class="criterion-fields">
            <CategoryFilter :model-value="filters.categories" @update:model-value="patch({ categories: $event })" />
            <LookupField :categories="filters.categories" id="filter-criterion" v-model="terms.criterion" target="criteria" label="Find a criterion by name or wording" @choose="choose" />
          </div>
          <div v-if="filters.categories.length || filters.criteria.length" class="selection-row" aria-label="Selected categories and criteria">
            <span v-for="category in filters.categories" :key="category" class="picked" data-testid="filter-selection"><span>{{ categoryLabel(category) }}</span><button type="button" :data-testid="`filter-category-remove-${category}`" :aria-label="`Remove category ${categoryLabel(category)}`" @click="patch({ categories: filters.categories.filter(value => value !== category) })">×</button></span>
            <span v-for="item in filters.criteria" :key="item.id" class="picked" data-testid="filter-selection"><span>{{ item.id }}</span><button type="button" :data-testid="`filter-criterion-remove-${item.id}`" :aria-label="`Remove criterion ${item.id}`" @click="patch({ criteria: filters.criteria.filter(value => value.id !== item.id) })">×</button></span>
          </div>
        </template>
      </div>
      <div v-else-if="index === 3" class="lookup-panel">
        <LookupField id="filter-language" v-model="terms.language" target="languages" label="Find a language" @choose="choose" />
        <div class="selection-row language-chips" data-testid="filter-language-shortcuts" aria-label="Selected and common languages">
          <span v-for="item in filters.languages" :key="item.id" class="picked" data-testid="filter-selection"><span>{{ item.label }}</span><button type="button" :data-testid="`filter-language-remove-${item.id}`" :aria-label="`Remove language ${item.label}`" @click="patch({ languages: filters.languages.filter(value => value.id !== item.id) })">×</button></span>
          <button v-for="item in commonLanguages.filter(label => !filters.languages.some(value => value.id === label.toLowerCase()))" :key="item" :data-testid="`filter-language-${item.toLowerCase()}`" type="button" aria-pressed="false" @click="language(item)">{{ item }}</button>
        </div>
      </div>
      <div v-else-if="index === 4" class="lookup-panel">
        <LookupField id="filter-project" v-model="terms.project" target="projects" label="Find a project" @choose="choose" />
        <div v-if="filters.projects.length" class="selection-row" aria-label="Selected projects">
          <span v-for="item in filters.projects" :key="item.id" class="picked" data-testid="filter-selection"><span>{{ item.name || `Project ${item.id}` }}</span><button type="button" :data-testid="`filter-project-remove-${item.id}`" :aria-label="`Remove project ${item.name || `Project ${item.id}`}`" @click="patch({ projects: filters.projects.filter(value => value.id !== item.id) })">×</button></span>
        </div>
      </div>
      <div v-else-if="index === 5" class="date-panel">
        <fieldset aria-label="Date to filter"><div class="radio-row"><label v-for="option in [{label:'Last updated',value:'updated_at'},{label:'Created',value:'created_at'}]" :key="option.value"><input type="radio" :data-testid="`filter-date-field-${option.value}`" name="date-field" :checked="filters.dateField === option.value" @change="patch({ dateField: option.value as Filters['dateField'] })"><span>{{ option.label }}</span></label></div></fieldset>
        <div class="date-fields"><label>On or after<input type="date" data-testid="filter-date-from" :value="filters.dateFrom" @input="patch({ dateFrom: ($event.target as HTMLInputElement).value })"></label><label>On or before<input type="date" data-testid="filter-date-to" :value="filters.dateTo" @input="patch({ dateTo: ($event.target as HTMLInputElement).value })"></label></div>
        <p class="control-note">Both dates included, in UTC.</p>
      </div>
      </template>
    </section>
  </div>
</template>
<style scoped>
.inline-filters { --filter-label-width: 88px; --filter-row-gap: var(--space-3); --filter-panel-height: calc(3 * var(--space-7)); margin-top: var(--space-4); font: var(--type-control); }
.filter-heading { display: grid; grid-template-columns: max-content minmax(0, 1fr) max-content; grid-template-areas: "label tabs actions"; align-items: center; gap: var(--space-4); border-bottom: 1px solid var(--rr-line); }
.groups-label { grid-area: label; font-weight: var(--weight-strong); white-space: nowrap; }
.filter-tabs { grid-area: tabs; display: flex; gap: var(--space-2); min-width: 0; overflow-x: auto; scrollbar-width: none; }
.filter-tabs button { flex: none; padding: var(--space-2) var(--space-2) var(--space-2) 0; border: 0; border-bottom: 2px solid transparent; background: none; color: var(--rr-muted); white-space: nowrap; }
.filter-tabs button[aria-selected=true] { color: var(--rr-ink); border-bottom-color: var(--rr-rule); font-weight: var(--weight-strong); }
.filter-tabs button { position: relative; }
.set-dot { position: absolute; right: 0; color: var(--rr-accent); font-size: 10px; vertical-align: 2px; }
.text-button { padding: 0; border: 0; background: none; color: var(--rr-accent); font: inherit; text-decoration: underline; text-underline-offset: 3px; }
.filter-actions { grid-area: actions; display: flex; align-items: center; min-height: 1lh; gap: var(--space-3); white-space: nowrap; }
.group-action { width: 5ch; min-height: 1lh; }
.all-action { width: 9ch; min-height: 1lh; }
/* Center within a shared height, balancing the card's 16px bottom inset above. */
.filter-panel { display: grid; align-content: center; height: var(--filter-panel-height); padding: var(--space-4) 0 0; outline-offset: 3px; }
fieldset { min-width: 0; margin: 0; padding: 0; border: 0; }
legend { padding: 0; margin-bottom: var(--space-1); font-weight: var(--weight-strong); }
.radio-row { display: flex; gap: var(--space-2) var(--space-4); flex-wrap: wrap; }
.radio-row label, .check { display: inline-flex; gap: var(--space-2); align-items: center; cursor: pointer; }
input[type=radio], input[type=checkbox] { margin: 0; accent-color: var(--rr-accent); width: 16px; height: 16px; flex: none; }
input + span { padding-inline: var(--space-1); }
input:checked + span { background: var(--rr-mark); box-shadow: 0 0 0 var(--space-half) var(--rr-mark); border-radius: 2px; }
label:has(input:disabled) { color: var(--rr-muted); cursor: default; }
.series-fields, .score-rows, .lookup-panel, .date-panel { display: grid; gap: var(--space-3); }
.series-row { display: grid; grid-template-columns: var(--filter-label-width) minmax(0, 1fr); align-items: start; gap: var(--filter-row-gap); }
.series-row .radio-row { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); max-width: 22rem; }
.series-choice { justify-self: start; padding: 0; border: 0; background: none; color: var(--rr-ink); font: var(--type-label); }
.series-choice:hover { text-decoration: underline; text-underline-offset: 3px; }
.control-note, .scope-note { margin: 0; font: var(--type-helper); color: var(--rr-muted); }
.scope-note { max-width: 550px; }
.lookup-panel { min-width: 0; gap: var(--space-2); }
.criterion-fields { display: grid; grid-template-columns: minmax(0, 240px) minmax(0, 1fr); align-items: start; gap: var(--space-2); }
.selection-row { display: flex; gap: var(--space-2); min-width: 0; align-items: center; overflow-x: auto; padding: var(--space-1); scrollbar-width: thin; }
.language-chips > button { flex: none; padding: var(--space-half) var(--space-2); font: inherit; border: 1px solid var(--rr-line-strong); background: var(--rr-surface); border-radius: 2px; }
.picked { display: inline-flex; justify-self: start; align-items: baseline; gap: var(--space-2); padding: var(--space-half) var(--space-1) var(--space-half) var(--space-2); background: var(--rr-mark); border: 1px solid var(--rr-line-strong); border-radius: 2px; flex: none; max-width: 100%; white-space: nowrap; }
.picked > span { overflow: hidden; text-overflow: ellipsis; }
.picked button { flex: none; border: 0; padding: 0 var(--space-1); background: none; color: var(--rr-muted); font: inherit; }
.date-panel { gap: var(--space-2); }
.date-fields { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); max-width: 440px; gap: var(--space-4); }
.date-fields label { display: grid; gap: var(--space-1); min-width: 0; }
.date-fields input { font: inherit; padding: var(--space-1) var(--space-2); min-width: 0; width: 100%; background: var(--rr-sunk); border: 1px solid var(--rr-line-strong); }
@media (max-width: 850px) {
  .filter-heading { grid-template-columns: minmax(0, 1fr) max-content; grid-template-areas: "label actions" "tabs tabs"; gap: var(--space-2) var(--space-4); }
}
@media (max-width: 640px) {
  .criterion-fields { grid-template-columns: minmax(0, 1fr); }
  .inline-filters { --filter-row-gap: var(--space-2); --filter-panel-height: calc(4 * var(--space-7)); }
  .date-fields { gap: var(--space-2); }
  .radio-row { gap: var(--space-2) var(--space-4); }
  .series-row { align-items: center; }
  .series-row .radio-row { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: var(--space-1); }
  .series-row .radio-row label { display: grid; justify-items: start; gap: var(--space-1); white-space: nowrap; font: var(--type-caption); }
  .series-row input:checked + span { box-shadow: none; }
}
@media (max-width: 360px) {
  .inline-filters { --filter-panel-height: calc(4 * var(--space-7) + var(--space-6)); }
  .date-fields { grid-template-columns: minmax(0, 1fr); }
  .series-row { grid-template-columns: minmax(0, 1fr); gap: var(--space-2); }
  .series-row .radio-row label { display: inline-flex; }
  .series-row .radio-row label, .series-choice { font: var(--type-caption); }
  .series-choice { font-weight: var(--weight-strong); }
}
@media (pointer: coarse) {
  .filter-actions > span { min-height: 44px; }
}
</style>
