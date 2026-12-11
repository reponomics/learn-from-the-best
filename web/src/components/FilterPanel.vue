<script setup lang="ts">
import { handleTabNavigation } from '../tab-keyboard'
import { computed, nextTick, ref, useId, watch } from 'vue'
import { ElButton, ElCheckbox, ElDatePicker, ElRadioButton, ElRadioGroup, ElTabs, ElTabPane } from 'element-plus'
import AdvancedFilters from './AdvancedFilters.vue'
import { changeAdvanced, hasAdvanced } from '../advanced-filters'
import ProgressFilter from './ProgressFilter.vue'
import LookupField from './LookupField.vue'
import CategoryFilter from './CategoryFilter.vue'
import SelectionChip from './SelectionChip.vue'
import YesNoToggle from './YesNoToggle.vue'
import { filterGroups } from '../filter-groups'
import { responseGroupLabel } from '../response-selection'
import { categoryLabel, rangeLabel } from '../search'
import type { Filters, Suggestion, SeriesSelection, RecordedStatus } from '../types'
const props = defineProps<{ filters: Filters }>()
const emit = defineEmits<{ 'update:filters': [Filters]; 'clear-filters': [] }>()
const groups = filterGroups.map(group => group.label)
const groupIds = filterGroups.map(group => group.id)
const active = ref(0)
const pointsLabelId = useId()
const root = ref<HTMLElement>()
watch(() => [props.filters.criteria.length, props.filters.languages.length, props.filters.projects.length], async (lengths, previous) => {
  if (!lengths.some((length, index) => length > previous[index])) return
  await nextTick()
  root.value?.querySelector<HTMLElement>('.selection-row > .picked:last-of-type')?.scrollIntoView?.({ block: 'nearest', inline: 'end' })
})
const terms = ref({ criterion: '', language: '', project: '' })
const answerStatuses: { value: RecordedStatus; label: string; id: string }[] = [
  { value: 'Met', label: 'Met', id: 'met' }, { value: 'Unmet', label: 'Unmet', id: 'unmet' },
  { value: 'N/A', label: 'N/A', id: 'na' }, { value: '?', label: 'Unanswered', id: 'unknown' },
  { value: 'No status', label: 'No status', id: 'none' },
]
function toggleStatus(status: RecordedStatus, checked: boolean) {
  patch({ statuses: checked ? [...props.filters.statuses, status] : props.filters.statuses.filter(value => value !== status) })
}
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
function statusValue(f: Filters): string {
  const points = f.advanced?.received_points
  return [...f.statuses, ...(points === 'yes' || points === 'no' ? [`Received points: ${points === 'yes' ? 'Yes' : 'No'}`] : [])].join(', ')
}
function dateValue(f: Filters): string {
  if (!f.dateFrom && !f.dateTo) return ''
  const field = f.dateField === 'updated_at' ? 'Updated' : 'Created'
  return `${field}, ${f.dateFrom || 'any date'} to ${f.dateTo || 'any date'}`
}
const groupValues = computed(() => {
  const f = props.filters
  return [seriesValue(f), scoreValue(f), [...f.categories.map(categoryLabel), ...f.criteria.map(item => item.id)].join(', '), statusValue(f), f.languages.map(item => item.label).join(', '), f.projects.map(item => item.name || `Project ${item.id}`).join(', '), dateValue(f)]
})
function patch(value: Partial<Filters>) { emit('update:filters', { ...props.filters, ...value }) }
function clearGroup(index: number) {
  const values: Partial<Filters>[] = [{ metalLevel: 'all', baselineLevel: 'all' }, { metal: null, baseline: null, baselineAnswered: '' }, { criteria: [], categories: [] }, { statuses: [], advanced: changeAdvanced(props.filters.advanced || {}, 'received_points', 'any') }, { languages: [] }, { projects: [] }, { dateField: 'updated_at', dateFrom: '', dateTo: '' }]
  patch(values[index])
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
    <div v-if="filters.responseGroup" class="response-group-context" data-testid="response-group-context">
      <span>Project group</span>
      <SelectionChip :label="responseGroupLabel(filters.responseGroup)" remove-label="Remove project group" remove-test-id="filter-response-group-remove" @remove="patch({ responseGroup: null })" />
    </div>
    <div class="filter-content">
      <div class="filter-toolbar">

        <div class="filter-actions">
          <span class="group-action"><ElButton
              :disabled="!groupValues[active]"
              :data-testid="`filter-${groupIds[active]}-clear`"
              text
              class="text-button"
              :aria-label="`Clear ${groups[active]?.toLowerCase()}`"
              :title="`Clear ${groups[active]?.toLowerCase()}`"
              @click="clearGroup(active)"><span class="action-label">Clear</span><svg class="action-icon" viewBox="0 0 20 20" fill="none" aria-hidden="true">
                <path
                  d="m5 5 10 10M15 5 5 15"
                  stroke="currentColor"
                  stroke-width="1.5"
                  stroke-linecap="round"
                /></svg></ElButton></span>
          <span class="all-action"><ElButton
              :disabled="!(groupValues.some(Boolean) || filters.conditions.length || filters.responseGroup || hasAdvanced(filters))"
              data-testid="filters-clear-all"
              text
              class="text-button"
              aria-label="Clear all filters"
              title="Clear all filters"
              @click="emit('clear-filters')"><span class="action-label">Clear all</span><svg class="action-icon" viewBox="0 0 20 20" fill="none" aria-hidden="true">
                <path
                  d="M4 7a6 6 0 1 1 0 6M4 3v4h4"
                  stroke="currentColor"
                  stroke-width="1.5"
                  stroke-linecap="round"
                  stroke-linejoin="round"
                /></svg></ElButton></span>
        </div>
      </div>
      <span class="filter-icon" title="Narrow by"><svg viewBox="0 0 20 20" fill="none" aria-hidden="true">
          <path
            d="M3 4h14l-5.5 6.5V16l-3-1.5v-4L3 4Z"
            stroke="currentColor"
            stroke-width="1.5"
            stroke-linejoin="round"
          /></svg></span>
      <ElTabs
        role="group"
        @keydown.capture="handleTabNavigation"
        v-model="active"
        class="filter-tabs"
        data-testid="filter-tabs"
        aria-label="Narrow by"
      >
        <ElTabPane v-for="(group, index) in groups" :key="group" :name="index">
          <template #label><span :data-testid="`filter-${groupIds[index]}-tab`" :data-set="Boolean(groupValues[index])">{{ group
              }}<span v-if="groupValues[index]" class="filter-set-description">, set: {{ groupValues[index] }}</span><span v-if="groupValues[index]" class="set-dot" aria-hidden="true">●</span></span></template>
          <section v-if="active === index" class="filter-panel">
            <template v-if="index === 0">
              <div v-if="matching" class="scope-note">
                Badge series and criterion filters apply to responses. Clear the project query to filter responses.
              </div>
              <div v-else class="series-fields">
                <div v-for="item in series" :key="item.id" class="series-row">
                  <ElButton
                    text
                    class="series-choice"
                    :data-testid="`filter-series-${item.id}`"
                    :aria-label="`${filters[item.key] === 'all' ? 'Uncheck' : 'Check'} all ${item.label} levels`"
                    @click="patch({ [item.key]: filters[item.key] === 'all' ? 'none' : 'all' })">{{ item.label }}</ElButton>
                  <div class="radio-row" role="group" :aria-label="`${item.label} criteria level`">
                    <ElCheckbox
                      v-for="level in item.levels"
                      :key="level.value"
                      :data-testid="`filter-${item.id}-level-${level.value}`"
                      :model-value="selected(filters[item.key], level.value)"
                      @update:model-value="toggleLevel(item, level.value, Boolean($event))">{{ level.label }}</ElCheckbox>
                  </div>
                </div>
              </div>
            </template>
            <div v-else-if="index === 1" class="score-rows">
              <ProgressFilter
                data-testid="filter-metal-progress"
                :model-value="filters.metal"
                label="Metal"
                gold
                @update:model-value="patch({ metal: $event })"
              />
              <ProgressFilter
                data-testid="filter-baseline-progress"
                :model-value="filters.baseline"
                label="Baseline"
                @update:model-value="patch({ baseline: $event })"
              />
            </div>
            <div v-else-if="index === 2" class="lookup-panel">
              <p v-if="matching" class="control-note">
                Criterion filters apply to responses. Clear the project query to choose a criterion.
              </p>
              <template v-else>
                <div class="criterion-fields">
                  <CategoryFilter
                    :model-value="filters.categories"
                    @update:model-value="patch({ categories: $event })"
                  />
                  <LookupField
                    :categories="filters.categories"
                    id="filter-criterion"
                    v-model="terms.criterion"
                    target="criteria"
                    label="Find a criterion by name or wording"
                    @choose="choose"
                  />
                </div>
                <div
                  v-if="filters.categories.length || filters.criteria.length"
                  class="selection-row"
                  aria-label="Selected categories and criteria"
                >
                  <SelectionChip
                    v-for="category in filters.categories"
                    :key="category"
                    class="picked"
                    data-testid="filter-selection"
                    :label="categoryLabel(category)"
                    :remove-test-id="`filter-category-remove-${category}`"
                    :remove-label="`Remove category ${categoryLabel(category)}`"
                    @remove="patch({ categories: filters.categories.filter((value) => value !== category) })"
                  />
                  <SelectionChip
                    v-for="item in filters.criteria"
                    :key="item.id"
                    class="picked"
                    data-testid="filter-selection"
                    :label="item.id"
                    :remove-test-id="`filter-criterion-remove-${item.id}`"
                    :remove-label="`Remove criterion ${item.id}`"
                    @remove="patch({ criteria: filters.criteria.filter((value) => value.id !== item.id) })"
                  />
                </div>
              </template>
            </div>
            <div v-else-if="index === 3" class="status-panel">
              <p v-if="matching" class="control-note">Answer status filters apply to responses. Clear the project query to filter responses.</p>
              <template v-else>
                <div class="radio-row" role="group" aria-label="Answer status">
                  <ElCheckbox v-for="status in answerStatuses" :key="status.value" :data-testid="`filter-status-${status.id}`" :model-value="filters.statuses.includes(status.value)" @update:model-value="toggleStatus(status.value, Boolean($event))">{{ status.label }}</ElCheckbox>
                </div>
                <div class="points-field">
                  <span :id="pointsLabelId">Received points</span>
                  <YesNoToggle data-testid="filter-received-points" :model-value="filters.advanced?.received_points" :aria-labelledby="pointsLabelId" @update:model-value="patch({ advanced: changeAdvanced(filters.advanced || {}, 'received_points', $event) })" />
                </div>
              </template>
            </div>
            <div v-else-if="index === 4" class="lookup-panel">
              <LookupField
                id="filter-language"
                v-model="terms.language"
                target="languages"
                label="Find a language"
                @choose="choose"
              />
              <div
                class="selection-row language-chips"
                data-testid="filter-language-shortcuts"
                aria-label="Selected and common languages"
              >
                <SelectionChip
                  v-for="item in filters.languages"
                  :key="item.id"
                  class="picked"
                  data-testid="filter-selection"
                  :label="item.label"
                  :remove-test-id="`filter-language-remove-${item.id}`"
                  :remove-label="`Remove language ${item.label}`"
                  @remove="patch({ languages: filters.languages.filter((value) => value.id !== item.id) })"
                />
                <ElButton
                  v-for="item in commonLanguages.filter(
                    (label) => !filters.languages.some((value) => value.id === label.toLowerCase()),
                  )"
                  :key="item"
                  :data-testid="`filter-language-${item.toLowerCase()}`"
                  aria-pressed="false"
                  @click="language(item)">{{ item }}</ElButton>
              </div>
            </div>
            <div v-else-if="index === 5" class="lookup-panel">
              <LookupField
                id="filter-project"
                v-model="terms.project"
                target="projects"
                label="Find a project"
                @choose="choose"
              />
              <div v-if="filters.projects.length" class="selection-row" aria-label="Selected projects">
                <SelectionChip
                  v-for="item in filters.projects"
                  :key="item.id"
                  class="picked"
                  data-testid="filter-selection"
                  :label="item.name || `Project ${item.id}`"
                  :remove-test-id="`filter-project-remove-${item.id}`"
                  :remove-label="`Remove project ${item.name || `Project ${item.id}`}`"
                  @remove="patch({ projects: filters.projects.filter((value) => value.id !== item.id) })"
                />
              </div>
            </div>
            <div v-else-if="index === 6" class="date-panel">
              <ElRadioGroup
                :model-value="filters.dateField"
                aria-label="Date to filter"
                @update:model-value="patch({ dateField: $event as Filters['dateField'] })"
              >
                <ElRadioButton value="updated_at" data-testid="filter-date-field-updated_at">Last updated</ElRadioButton>
                <ElRadioButton value="created_at" data-testid="filter-date-field-created_at">Created</ElRadioButton>
              </ElRadioGroup>
              <div class="date-fields">
                <ElDatePicker
                  id="filter-date-from"
                  data-testid="filter-date-from"
                  :model-value="filters.dateFrom"
                  type="date"
                  value-format="YYYY-MM-DD"
                  format="YYYY-MM-DD"
                  placeholder="On or after"
                  aria-label="On or after"
                  @update:model-value="patch({ dateFrom: $event || '' })"
                />
                <ElDatePicker
                  id="filter-date-to"
                  data-testid="filter-date-to"
                  :model-value="filters.dateTo"
                  type="date"
                  value-format="YYYY-MM-DD"
                  format="YYYY-MM-DD"
                  placeholder="On or before"
                  aria-label="On or before"
                  @update:model-value="patch({ dateTo: $event || '' })"
                />
              </div>
            </div>

          </section>
        </ElTabPane>
      </ElTabs>
    </div>
    <AdvancedFilters v-if="!matching" :filters="filters" @update:filters="emit('update:filters', $event)" />
  </div>
</template>
<style scoped>
.inline-filters { --filter-label-width: 88px; --filter-row-gap: var(--space-3); --filter-panel-height: 96px; position: relative; margin-top: var(--space-2); font: var(--type-control); }
.response-group-context { display: grid; gap: var(--space-2); margin-bottom: var(--space-3); color: var(--rr-muted); font: var(--type-caption); }
.response-group-context .selection-chip { justify-self: start; }
.response-group-context :deep(.selection-chip-label) { white-space: normal; overflow-wrap: anywhere; }
.filter-toolbar { position: absolute; top: 0; right: 0; z-index: 1; display: flex; align-items: center; height: 44px; }
.filter-content { position: relative; }
.filter-icon { position: absolute; left: 0; top: 13px; display: flex; color: var(--rr-muted); }
.filter-icon svg { width: 18px; height: 18px; }
.filter-tabs { min-width: 0; }
.filter-tabs :deep(.el-tabs__header) { margin: 0 76px 0 26px; }
.filter-tabs :deep(.el-tabs__item) { height: 44px; font-weight: 400; color: var(--rr-muted); }
.filter-tabs :deep(.el-tabs__item:hover) { color: var(--rr-accent); background: var(--el-color-primary-light-9); }
.filter-tabs :deep(.el-tabs__item.is-active) { color: var(--rr-ink); font-weight: var(--weight-strong); }
.filter-tabs :deep(.el-tabs__active-bar) { height: 2px; background: var(--rr-accent); }
.filter-tabs :deep(.el-tabs__nav-wrap::after) { height: 1px; background: var(--rr-line); }
.filter-tabs :deep(.el-tabs__item span[data-testid]) { display: inline-flex; align-items: center; gap: 5px; }
.filter-set-description { position: absolute; width: 1px; height: 1px; padding: 0; margin: -1px; overflow: hidden; clip-path: inset(50%); white-space: nowrap; border: 0; }
.set-dot { color: var(--rr-accent); font-size: 8px; }
.text-button { border: 0; background: none; color: var(--rr-accent); font: inherit; text-decoration: underline; text-underline-offset: 3px; }
.filter-actions { margin-left: auto; display: flex; align-items: center; min-height: 1lh; gap: 0; white-space: nowrap; }
.filter-actions > span { width: 36px; }
.filter-actions .el-button { width: 36px; height: 36px; padding: 0; }
.action-label { display: none; }
/* Reserve a steady minimum while allowing expanded content to grow. */
.filter-panel { display: grid; align-content: start; min-height: var(--filter-panel-height); padding: var(--space-3) var(--space-1) var(--space-1); outline-offset: 3px; }
.points-field { display: flex; align-items: center; gap: var(--space-3); }
.radio-row { display: flex; gap: var(--space-2) var(--space-4); flex-wrap: wrap; }
.radio-row :deep(.el-checkbox) { margin-right: 0; height: 32px; }
.series-fields, .score-rows, .lookup-panel, .date-panel, .status-panel { display: grid; gap: var(--space-2); }
@media (min-width: 700px) {
  .score-rows { grid-template-columns: repeat(2, minmax(0, 1fr)); gap: var(--space-2) var(--space-6); }
}
.series-row { display: grid; grid-template-columns: var(--filter-label-width) minmax(0, 1fr); align-items: start; gap: var(--filter-row-gap); }
.series-row .radio-row { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); max-width: 22rem; }
.series-choice.el-button { justify-self: start; border: 0; background: none; color: var(--rr-ink); font: var(--type-label); }
.series-choice:hover { text-decoration: underline; text-underline-offset: 3px; }
.control-note, .scope-note { margin: 0; font: var(--type-helper); color: var(--rr-muted); }
.scope-note { max-width: 550px; }
.lookup-panel { min-width: 0; gap: var(--space-2); }
.criterion-fields { display: grid; grid-template-columns: minmax(0, 240px) minmax(0, 1fr); align-items: start; gap: var(--space-2); }
.selection-row { display: flex; gap: var(--space-2); min-width: 0; align-items: center; overflow-x: auto; padding: var(--space-1); scrollbar-width: thin; }
.language-chips > .el-button { margin-left: 0; height: 30px; flex: none; padding: var(--space-half) var(--space-2); font: inherit; border: 1px solid var(--rr-line-strong); background: var(--rr-surface); border-radius: 6px; }
.date-panel { gap: var(--space-2); }
.date-fields { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); max-width: 440px; gap: var(--space-4); }
.date-fields :deep(.el-date-editor) { width: 100%; min-width: 0; }
.action-icon { display: block; width: 18px; height: 18px; }
@media (max-width: 640px) {
  .filter-panel { align-content: start; }
  .status-panel .radio-row { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .criterion-fields { grid-template-columns: minmax(0, 1fr); }
  .inline-filters { --filter-row-gap: var(--space-2); --filter-panel-height: 96px; }
  .date-fields { gap: var(--space-2); }
  .radio-row { gap: var(--space-2) var(--space-4); }
  .series-row { align-items: center; }
  .series-row .radio-row { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: var(--space-1); }
  .series-row :deep(.el-checkbox__label) { padding-left: 5px; font-size: 13px; }
}
@media (max-width: 360px) {
  .series-row { grid-template-columns: 64px minmax(0, 1fr); }
  .series-row :deep(.el-checkbox) { flex-direction: column; justify-content: center; gap: var(--space-1); height: 44px; }
  .series-row :deep(.el-checkbox__label) { padding-left: 0; line-height: 1.2; }
  .series-choice { font: var(--type-caption); font-weight: var(--weight-strong); }
}
@media (pointer: coarse) {
  .inline-filters { --filter-panel-height: 96px; }
  .filter-actions > span { width: 44px; min-height: 44px; }
  .filter-actions .el-button { width: 44px; min-height: 44px; }
  .filter-tabs :deep(.el-tabs__header) { margin-right: 92px; }
  .radio-row :deep(.el-checkbox), .language-chips > .el-button { min-height: 44px; }
}
</style>
