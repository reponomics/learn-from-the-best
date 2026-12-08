<script setup lang="ts">
import { computed, nextTick, ref, useId } from 'vue'
import { ElButton, ElOption, ElSelect, type ButtonInstance } from 'element-plus'
import { changeAdvanced } from '../advanced-filters'
import type { AdvancedFilters as AdvancedFilterValues, Filters, TriState } from '../types'

const props = defineProps<{ filters: Filters }>()
const emit = defineEmits<{ 'update:filters': [Filters] }>()
const expanded = ref(false)
const disclosure = ref<ButtonInstance>()
const panelId = useId()
const options: { value: TriState; label: string }[] = [
  { value: 'any', label: 'Any' }, { value: 'yes', label: 'Yes' }, { value: 'no', label: 'No' },
]
const toggleOptions = [{ value: 'yes', label: 'Yes' }, { value: 'no', label: 'No' }] as const
const requirements = [
  { key: 'na_allowed', label: 'N/A allowed', short: 'N/A allowed' },
  { key: 'na_justification_required', label: 'Justification required for N/A', short: 'N/A justification' },
  { key: 'met_justification_required', label: 'Justification required for Met', short: 'Met justification' },
  { key: 'met_url_required', label: 'URL required for Met', short: 'Met URL' },
] as const
const requirementGroups = [
  { label: 'N/A', fields: requirements.slice(0, 2) },
  { label: 'Met', fields: requirements.slice(2) },
]
const questions = [
  { key: 'justification_present', label: 'Has justification?', short: 'Justification' },
  { key: 'justification_length', label: 'Has 5+ characters?', short: '5+' },
  { key: 'justification_url', label: 'Contains URL-like text?', short: 'URL' },
] as const
const fields = [...requirements, ...questions]
const values = computed(() => props.filters.advanced || {})
const visibleQuestions = computed(() => questions.filter((_, index) => index === 0 || (values.value.justification_present === 'yes' && (index === 1 || values.value.justification_length === 'yes'))))
const pills = computed(() => fields.flatMap(field => {
  const value = values.value[field.key]
  return value === 'yes' || value === 'no' ? [{ ...field, value, description: `${field.label.replace(/\?$/, '')}: ${value === 'yes' ? 'Yes' : 'No'}` }] : []
}))
const pillGroups = computed(() => [
  { label: 'Criterion requirements', pills: pills.value.filter(pill => requirements.some(field => field.key === pill.key)) },
  { label: 'Justification', pills: pills.value.filter(pill => questions.some(field => field.key === pill.key)) },
].filter(group => group.pills.length))
function change(key: keyof AdvancedFilterValues, value: TriState) {
  emit('update:filters', { ...props.filters, advanced: changeAdvanced(values.value, key, value) })
}
async function remove(key: keyof AdvancedFilterValues) {
  change(key, 'any')
  await nextTick()
  disclosure.value?.ref?.focus()
}
function clear() { emit('update:filters', { ...props.filters, advanced: {} }) }
</script>

<template>
  <div class="advanced-filters instant-controls" data-testid="advanced-filters">
    <div class="advanced-header">
      <ElButton ref="disclosure" text class="advanced-toggle" data-testid="advanced-toggle" aria-label="Advanced filters" :aria-expanded="expanded" :aria-controls="panelId" @click="expanded = !expanded">
        <svg class="disclosure-arrow" :class="{ expanded }" viewBox="0 0 20 20" aria-hidden="true"><path d="m7 4 6 6-6 6" fill="none" stroke="currentColor" stroke-width="1.5" /></svg>
      </ElButton>
      <span class="advanced-title" data-testid="advanced-label">Advanced filters</span>
      <span v-if="pills.length" class="advanced-pills" data-testid="advanced-filter-pills">
        <span v-for="group in pillGroups" :key="group.label" class="pill-group" role="group" :aria-label="group.label">
          <span class="pill-group-label">{{ group.label }}</span>
          <ElButton v-for="pill in group.pills" :key="pill.key" class="advanced-pill" size="small" round :title="`Remove ${pill.description}`" :aria-label="`Remove ${pill.description}`" :data-testid="`advanced-pill-${pill.key}`" @click="remove(pill.key)">
            <span aria-hidden="true">{{ pill.short }} {{ pill.value === 'yes' ? '✓' : '×' }}</span>
          </ElButton>
        </span>
      </span>
    </div>
    <div v-show="expanded" :id="panelId" class="advanced-content" role="region" aria-label="Advanced filters">
        <fieldset class="requirement-fields">
          <legend>Criterion requirements</legend>
          <div class="requirement-grid">
            <div v-for="group in requirementGroups" :key="group.label" class="requirement-group" role="group" :aria-label="group.label">
              <div v-for="field in group.fields" :key="field.key" class="requirement-field">
                <span>{{ field.label }}</span>
                <ElSelect popper-class="instant-controls" :id="`advanced-${field.key}`" :data-testid="`advanced-${field.key}`" :model-value="values[field.key] || 'any'" :aria-label="field.label" @update:model-value="change(field.key, $event as TriState)">
                  <ElOption v-for="option in options" :key="option.value" :value="option.value" :label="option.label" />
                </ElSelect>
              </div>
            </div>
          </div>
        </fieldset>
        <fieldset class="justification-fields">
          <legend>Justification</legend>
          <div class="justification-questions">
            <div v-for="(question, index) in visibleQuestions" :key="question.key" class="justification-question" :class="{ 'follow-up': index > 0 }" :style="{ '--question-depth': index }">
              <span :id="`advanced-label-${question.key}`">{{ question.label }}</span>
              <div class="justification-toggles" role="group" :data-testid="`advanced-${question.key}`" :aria-labelledby="`advanced-label-${question.key}`">
                <ElButton v-for="option in toggleOptions" :key="option.value" class="justification-toggle" :data-value="option.value" :aria-pressed="values[question.key] === option.value" @click="change(question.key, values[question.key] === option.value ? 'any' : option.value)">{{ option.label }}</ElButton>
              </div>
            </div>
          </div>
        </fieldset>
        <ElButton v-if="pills.length" text class="clear-advanced" data-testid="advanced-clear" @click="clear">Clear advanced filters</ElButton>
    </div>
  </div>
</template>

<style scoped>
.advanced-filters { margin-top: var(--space-2); border-top: 1px solid var(--rr-line); }
.advanced-header { position: relative; display: flex; flex-wrap: wrap; align-items: center; gap: var(--space-2); min-height: 44px; padding: var(--space-2) calc(20px + var(--control-inset)) var(--space-2) var(--control-inset); }
.advanced-toggle.el-button { position: absolute; inset: 0; width: 100%; height: 100%; margin: 0; padding: var(--space-2) var(--control-inset); justify-content: flex-end; align-items: flex-start; color: var(--rr-muted); border-radius: 0; }
.advanced-toggle.el-button:focus-visible { outline: 2px solid var(--rr-accent); outline-offset: 2px; }
.disclosure-arrow { width: 16px; height: 16px; }
.disclosure-arrow.expanded { transform: rotate(90deg); }
.advanced-title { position: relative; flex: none; color: var(--rr-muted); font: var(--type-control); pointer-events: none; }
.advanced-pills { position: relative; display: flex; flex: 1 1 100%; flex-wrap: wrap; gap: var(--space-2) var(--space-4); pointer-events: none; }
.pill-group { display: flex; flex-wrap: wrap; align-items: center; gap: var(--space-1); }
.pill-group-label { color: var(--rr-muted); font: var(--type-caption); margin-right: var(--space-1); }
.advanced-pill { pointer-events: auto; }
.advanced-pill.el-button { margin: 0; padding: 2px 8px; height: auto; min-height: 24px; font: var(--type-caption); color: var(--rr-accent); border-color: var(--el-color-primary-light-8); background: var(--el-color-primary-light-9); }
.advanced-pill.el-button:hover { border-color: var(--rr-accent); }
.advanced-content { display: grid; gap: var(--space-4); padding: var(--space-2) var(--space-1); }
fieldset { min-width: 0; margin: 0; padding: 0; border: 0; }
legend { padding: 0; margin-bottom: var(--space-2); color: var(--rr-muted); font: var(--type-caption); }
.requirement-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: var(--space-4) var(--space-6); }
.requirement-group { display: grid; align-content: start; gap: var(--space-2); }
.requirement-field { display: grid; grid-template-columns: minmax(0, 1fr) 88px; align-items: center; gap: var(--space-2); }
.requirement-field .el-select { width: 100%; }
.justification-questions { display: grid; gap: var(--space-2); }
.justification-question { display: flex; align-items: center; justify-content: space-between; gap: var(--space-2); max-width: 440px; }
.justification-question.follow-up { margin-left: calc(var(--question-depth) * var(--space-3)); padding-left: var(--space-3); border-left: 2px solid var(--rr-line); }
.justification-toggles { display: flex; flex: none; gap: var(--space-1); padding: var(--space-1); border-radius: var(--el-border-radius-base); background: var(--rr-sunk); }
.justification-toggle.el-button { min-width: 48px; margin: 0; padding: 9px 12px; box-shadow: 0 2px 0 var(--rr-line); }
.justification-toggle.el-button[aria-pressed="true"] { color: var(--rr-surface); background: var(--rr-accent); border-color: var(--rr-accent); box-shadow: inset 0 2px 3px rgb(0 0 0 / 20%); transform: translateY(1px); }
.justification-toggle.el-button:active { transform: translateY(2px); box-shadow: inset 0 1px 2px rgb(0 0 0 / 20%); }
@media (hover: hover) {
  .justification-toggle.el-button[aria-pressed="false"]:hover { transform: translateY(-1px); border-color: var(--rr-accent); }
  .justification-toggle.el-button[aria-pressed="true"]:hover { background: var(--rr-accent-hover); }
  .justification-toggle.el-button:active { transform: translateY(2px); }
}
.clear-advanced.el-button { justify-self: start; height: auto; color: var(--rr-accent); font: var(--type-caption); text-decoration: underline; text-underline-offset: 3px; }
@media (max-width: 640px) {
  .requirement-grid { grid-template-columns: minmax(0, 1fr); }
}
@media (max-width: 400px) {
  .justification-question { align-items: start; flex-direction: column; }
}
@media (pointer: coarse) {
  .justification-toggle.el-button { min-height: 44px; }
  .clear-advanced.el-button, .advanced-pill.el-button { min-height: 44px; }
}
</style>
