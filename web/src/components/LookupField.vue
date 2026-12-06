<script setup lang="ts">
import { computed, ref, useId, watch } from 'vue'
import { ElAutocomplete, type AutocompleteInstance } from 'element-plus'
import { MAX_QUERY_LENGTH } from '../search-limits'
import { useSuggestions } from '../useSuggestions'
import type { SearchTarget, Suggestion } from '../types'

const props = defineProps<{ modelValue: string; target: SearchTarget; label: string; id?: string; categories?: string[]; disabled?: boolean; placeholder?: string; inputTestId?: string; emptyMessage?: string; submitOnEnter?: boolean }>()
const emit = defineEmits<{ 'update:modelValue': [string]; choose: [Suggestion]; submit: [] }>()
const generatedId = useId()
const inputId = computed(() => props.id || `lookup-${generatedId}`)
const term = computed({ get: () => props.modelValue, set: value => emit('update:modelValue', value) })
const { options, error, busy, completed } = useSuggestions(term, computed(() => props.target), computed(() => props.categories || []))
const control = ref<AutocompleteInstance>()
const open = ref(false)
const message = computed(() => error.value || (busy.value ? 'Finding matches…' : completed.value && !options.value.length ? (props.emptyMessage || 'No matches. Try another term.') : ''))
// The shared request layer owns debounce, cancellation and stale-result rejection.
// Refresh the library's suggestions without reopening a dismissed popup.
watch(options, () => { void control.value?.getData(term.value) }, { flush: 'post' })
watch(() => props.disabled, disabled => { if (disabled) dismiss() })
function submit(event: KeyboardEvent) {
  if (!props.submitOnEnter || (control.value?.activated && control.value.highlightedIndex >= 0)) return
  event.preventDefault()
  dismiss()
  emit('submit')
}
function dismiss() { open.value = false; control.value?.close() }
function choose(item: { id?: unknown }) {
  const option = options.value.find(option => option.id === item.id)
  if (option) emit('choose', option)
  dismiss()
}
defineExpose({ focus: () => control.value?.focus() })
</script>
<template>
  <div class="lookup-field" data-testid="lookup-field">
    <ElAutocomplete ref="control" :id="inputId" :data-testid="inputTestId || `lookup-${target}`" v-model="term" :aria-label="label" :placeholder="placeholder || label" :disabled="disabled" :maxlength="MAX_QUERY_LENGTH" :fetch-suggestions="options" value-key="label" :debounce="0" fit-input-width :show-arrow="false" popper-class="lookup-popup" :aria-describedby="open && message ? `${inputId}-status` : undefined" @select="choose" @focus="open = true" @input="open = true" @blur="dismiss" @keydown.esc="dismiss" @keydown.enter.capture="submit">
      <template #prefix><svg viewBox="0 0 20 20" fill="none" aria-hidden="true"><circle cx="8.5" cy="8.5" r="5.5" stroke="currentColor" stroke-width="1.5" /><path d="m13 13 4 4" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" /></svg></template>
      <template #default="{ item }">
        <div :data-testid="`lookup-${target}-option-${item.id}`" class="lookup-option"><strong>{{ item.label }}</strong><span v-if="item.description">{{ item.description }}</span></div>
      </template>
    </ElAutocomplete>
    <p v-if="open && message" :id="`${inputId}-status`" class="lookup-message" role="status">{{ message }}</p>
  </div>
</template>
<style scoped>
.lookup-field { position: relative; min-width: 0; width: 100%; }
.el-autocomplete { display: block; width: 100%; }
.lookup-message { margin: var(--space-1) 0 0; font: var(--type-caption); color: var(--rr-muted); }
.lookup-option { padding-block: 7px; line-height: 1.4; }
.lookup-option strong { display: block; overflow-wrap: anywhere; font-weight: 600; }
.lookup-option span { display: block; white-space: normal; overflow-wrap: anywhere; font-size: 13px; color: var(--rr-muted); margin-top: 3px; }
</style>
