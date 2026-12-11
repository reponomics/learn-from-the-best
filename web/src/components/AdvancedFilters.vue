<script setup lang="ts">
import { computed, nextTick, ref, useId } from 'vue'
import { ElButton } from 'element-plus'
import AnimatedDisclosure from './AnimatedDisclosure.vue'
import SelectionChip from './SelectionChip.vue'
import YesNoToggle from './YesNoToggle.vue'
import { changeAdvanced, normalizeAdvanced } from '../advanced-filters'
import type { AdvancedFilters as AdvancedFilterValues, Filters, TriState } from '../types'

const props = defineProps<{ filters: Filters }>()
const emit = defineEmits<{ 'update:filters': [Filters] }>()
const disclosure = ref<{ focus: () => void }>()
const id = useId()
const requirements = [
  { key: 'na_allowed', label: 'N/A allowed', short: 'N/A allowed' },
  { key: 'na_justification_required', label: 'Justification required for N/A', short: 'N/A justification' },
  { key: 'met_justification_required', label: 'Justification required for Met', short: 'Met justification' },
  { key: 'met_url_required', label: 'URL required for Met', short: 'Met URL' },
] as const
const questions = [
  { key: 'justification_present', label: 'Has justification?', short: 'Justification' },
  { key: 'justification_length', label: 'Has 5+ characters?', short: '5+' },
  { key: 'justification_url', label: 'Contains URL-like text?', short: 'URL' },
] as const
const fields = [...requirements, ...questions]
const values = computed(() => props.filters.advanced || {})
const pills = computed(() => fields.flatMap(field => {
  const value = values.value[field.key]
  return value === 'yes' || value === 'no' ? [{ ...field, value, description: `${field.label.replace(/\?$/, '')}: ${value === 'yes' ? 'Yes' : 'No'}` }] : []
}))
function unavailable(index: number) {
  return index > 0 && (values.value.justification_present !== 'yes' || (index > 1 && values.value.justification_length !== 'yes'))
}
function change(key: keyof AdvancedFilterValues, value: TriState) {
  emit('update:filters', { ...props.filters, advanced: changeAdvanced(values.value, key, value) })
}
async function remove(key: keyof AdvancedFilterValues) {
  change(key, 'any')
  await nextTick()
  disclosure.value?.focus()
}
async function clear() {
  emit('update:filters', { ...props.filters, advanced: normalizeAdvanced({ received_points: values.value.received_points }) })
  await nextTick()
  disclosure.value?.focus()
}
</script>

<template>
  <div class="advanced-filters instant-controls" data-testid="advanced-filters">
    <AnimatedDisclosure ref="disclosure" :animated="false" label="Advanced filters">
      <div class="advanced-content">
        <fieldset class="requirement-fields">
          <legend>Criterion requirements</legend>
          <div class="requirement-grid">
            <div v-for="field in requirements" :key="field.key" class="requirement-field">
              <span :id="`${id}-${field.key}`">{{ field.label }}</span>
              <YesNoToggle :data-testid="`advanced-${field.key}`" :model-value="values[field.key]" :aria-labelledby="`${id}-${field.key}`" @update:model-value="change(field.key, $event)" />
            </div>
          </div>
        </fieldset>
        <fieldset class="justification-fields">
          <legend>Justification</legend>
          <div class="justification-questions">
            <div v-for="(question, index) in questions" :key="question.key" class="justification-question" :class="{ 'follow-up': index > 0, unavailable: unavailable(index) }">
              <span :id="`${id}-${question.key}`">{{ question.label }}</span>
              <YesNoToggle :data-testid="`advanced-${question.key}`" :model-value="values[question.key]" :disabled="unavailable(index)" :aria-labelledby="`${id}-${question.key}`" @update:model-value="change(question.key, $event)" />
            </div>
          </div>
        </fieldset>
      </div>
    </AnimatedDisclosure>
    <div v-if="pills.length" class="advanced-selections">
      <div class="advanced-pills" data-testid="advanced-filter-pills" role="group" aria-label="Selected advanced filters" tabindex="0">
        <SelectionChip v-for="pill in pills" :key="pill.key" :label="`${pill.short} ${pill.value === 'yes' ? '✓' : '−'}`" :title="pill.description" :remove-label="`Remove ${pill.description}`" :remove-test-id="`advanced-pill-${pill.key}`" @remove="remove(pill.key)" />
      </div>
      <ElButton text class="clear-advanced" data-testid="advanced-clear" aria-label="Clear advanced filters" title="Clear advanced filters" @click="clear"><svg viewBox="0 0 20 20" fill="none" aria-hidden="true"><path d="M4 7a6 6 0 1 1 0 6M4 3v4h4" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" /></svg></ElButton>
    </div>
  </div>
</template>

<style scoped>
.advanced-filters { margin-top: var(--space-1); border-top: 1px solid var(--rr-line); }
.advanced-filters :deep(summary) { min-height: 36px; align-items: center; }
.advanced-content { display: grid; grid-template-columns: minmax(0, 1.3fr) minmax(0, 1fr); gap: var(--space-5); padding: var(--space-2) var(--space-1) var(--space-3); }
fieldset { min-width: 0; margin: 0; padding: 0; border: 0; }
legend { padding: 0; margin-bottom: var(--space-2); color: var(--rr-muted); font: var(--type-caption); }
.requirement-grid { display: grid; gap: var(--space-2) var(--space-4); }
.requirement-field, .justification-question { display: grid; grid-template-columns: minmax(0, 1fr) auto; align-items: center; gap: var(--space-2); }
.justification-questions { display: grid; gap: var(--space-2); }
.justification-question.follow-up { margin-left: var(--space-3); padding-left: var(--space-2); border-left: 2px solid var(--rr-line); }
.justification-question.unavailable { color: var(--rr-muted); }
.advanced-selections { display: flex; align-items: center; gap: var(--space-1); min-width: 0; }
.advanced-pills { display: flex; flex: 1; gap: var(--space-1); overflow-x: auto; padding: var(--space-1); scrollbar-width: thin; }
.clear-advanced.el-button { flex: none; width: 32px; height: 32px; padding: var(--space-1); color: var(--rr-accent); }
@media (min-width: 1100px) {
  .requirement-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .requirement-field { min-height: 48px; }
}
@media (max-width: 640px) {
  .advanced-content { grid-template-columns: minmax(0, 1fr); gap: var(--space-3); }
}
@media (pointer: coarse) {
  .advanced-filters :deep(summary), .clear-advanced.el-button { min-height: 44px; }
  .clear-advanced.el-button { min-width: 44px; }
}
</style>
